# WebAuthn and Passkeys Lifecycle Reference

Operational patterns for modern WebAuthn Level 3 and Passkeys deployments: capability discovery, JSON serialization helpers, credential state synchronization (Signal API), conditional creation, immediate mediation, step-up binding, and post-quantum COSE identifiers. Standards and browser support notes were resolved against W3C WebAuthn Level 3, IANA COSE, and MDN (`resolved 2026-12-15`).

---

## 1. Capability Discovery: `getClientCapabilities()`

Replace fragmented feature checks (`isUserVerifyingPlatformAuthenticatorAvailable()`, `isConditionalMediationAvailable()`) with the unified WebAuthn Level 3 method:

```javascript
if (typeof PublicKeyCredential.getClientCapabilities === "function") {
  const caps = await PublicKeyCredential.getClientCapabilities();
  // Inspect boolean capability flags returned by the browser capability map
  // (conditional creation/mediation, hybrid transport, platform authenticator,
  // and Passkeys Signal API support).
}
```

- Always feature-detect `getClientCapabilities` and keep legacy fallbacks for older browsers.
- Gate UI affordances (such as passkey upgrade prompts or autofill mediation) on the returned capability map rather than User-Agent sniffing.

---

## 2. Standard JSON Helpers

Eliminate hand-rolled Base64URL ↔ `ArrayBuffer` conversion bugs using the WebAuthn Level 3 JSON helpers:

- **Registration**: `const options = PublicKeyCredential.parseCreationOptionsFromJSON(serverJson);`
- **Authentication**: `const options = PublicKeyCredential.parseRequestOptionsFromJSON(serverJson);`
- **Submission**: `const payload = credential.toJSON();` (returns a JSON-serializable object with unpadded Base64URL fields ready for `JSON.stringify()`).

Feature-detect these methods before calling them if supporting browsers predating WebAuthn Level 3 JSON helpers (`resolved 2026-12-15`: Baseline newly available across modern Chromium, Safari, and Firefox).

---

## 3. Passkeys Signal API (Synchronizing RP State with Authenticators)

When a user deletes a passkey on the server, changes their username, or attempts to sign in with a revoked credential, the authenticator/password manager can drift out of sync with the Relying Party (RP). The Signal API notifies the client provider to update or prune stale passkeys:

1. **`PublicKeyCredential.signalUnknownCredential({ rpId, credentialId })`**:
   - Call when authentication fails because the presented `credentialId` does not exist on the server.
2. **`PublicKeyCredential.signalAllAcceptedCredentials({ rpId, userId, allAcceptedCredentialIds })`**:
   - Call after login or credential management changes to declare the authoritative list of active credential IDs for `userId`; the authenticator hides or removes credentials not in the list.
3. **`PublicKeyCredential.signalCurrentUserDetails({ rpId, userId, name, displayName })`**:
   - Call when the user updates their username or display name so the account chooser stays accurate.

**Mandatory Signal API rules**:
- **Unpadded Base64URL encoding**: `credentialId`, `userId`, and every entry in `allAcceptedCredentialIds` MUST be unpadded Base64URL strings (no `=` padding, `-`/`_` alphabet).
- **Server-provided `rpId`**: always obtain `rpId` from the server's authoritative RP configuration — never derive it blindly from `window.location.hostname` (which breaks on multi-subdomain RPs such as `auth.example.com` vs `example.com`).
- **Best-effort / non-blocking**: feature-detect each `signal*` method and catch/ignore rejections; Signal API calls are hints to the provider, not server-side authorization controls.

---

## 4. Conditional Create (Silent Passkey Upgrade)

After a user completes a password or legacy MFA login, RPs can request a background passkey registration without showing a disruptive modal:

```javascript
const credential = await navigator.credentials.create({
  mediation: "conditional",
  publicKey: PublicKeyCredential.parseCreationOptionsFromJSON(optionsJson),
});
```

- Only invoke when `caps.conditionalCreate` is `true` and the user has just authenticated with a strong session.
- Always surface a clear confirmation notification if a passkey is created, and provide an account-settings screen to inspect and revoke passkeys.

---

## 5. Immediate Mediation (`uiMode: "immediate"` / `mediation: "immediate"`)

Standard modal WebAuthn prompts fall back to cross-device QR flows even when the user has no passkey on the current device, causing friction for returning password users.

- Immediate mediation requests a credential **only** if a matching local passkey (or federated/password credential, depending on request options) is immediately available; otherwise it rejects quickly with `NotAllowedError` so the app can render its standard sign-in form cleanly.
- **Support caveat (`resolved 2026-12-15`)**: evolving WebAuthn / Credential Management Level 3 feature with limited browser availability — feature-detect and fall back to conditional autofill (`mediation: "conditional"`) or explicit sign-in buttons.

---

## 6. Step-Up Authentication and `allowCredentials` Account Binding

During step-up authentication or re-authentication for sensitive actions (wire transfer, MFA change, privilege elevation), **never** send an empty `allowCredentials` list if you want to verify the *currently signed-in* user.

- An empty `allowCredentials` permits *any* discoverable credential for the RP — including a different account owned by another person on a shared device.
- **Rule**: populate `allowCredentials` with the exact list of registered credential IDs belonging to the authenticated session's `userId`, and verify on the server that the returned credential belongs to that `userId` and has `UV` (User Verification) set.

---

## 7. Post-Quantum ML-DSA COSE Algorithm Identifiers

To prepare Relying Parties and WebAuthn libraries for post-quantum attestation and assertion signatures, IANA COSE defines the following algorithm identifiers for NIST FIPS 204 (ML-DSA):

| Algorithm | COSE Algorithm ID | NIST Security Category |
| :--- | :---: | :---: |
| **ML-DSA-44** | `-48` | Category 2 |
| **ML-DSA-65** | `-49` | Category 3 |
| **ML-DSA-87** | `-50` | Category 5 |

- **Support caveat (`resolved 2026-12-15`)**: COSE identifiers are registered per IETF COSE ML-DSA (`draft-ietf-cose-dilithium` / IANA COSE Algorithms registry), but hardware/platform authenticator and browser support in WebAuthn `pubKeyCredParams` remains experimental. Always include classical algorithms (`ES256` = `-7`, `EdDSA` = `-8`, `RS256` = `-257`) alongside PQC parameters so registration never fails on current authenticators.

---

## Version Sources

- **W3C WebAuthn Level 3** (`resolved 2026-12-15`) — https://www.w3.org/TR/webauthn-3/
- **IANA COSE Algorithms Registry** (`resolved 2026-12-15`) — https://www.iana.org/assignments/cose/cose.xhtml
- **MDN Web Authentication API** (`resolved 2026-12-15`) — https://developer.mozilla.org/en-US/docs/Web/API/Web_Authentication_API
