---
name: cryptography-pqc-standards
description: "Acts as a senior specialist in Cryptographic Engineering, Post-Quantum Cryptography (PQC FIPS 203/204/205), Public Key Infrastructure (PKI X.509v3), Key Management (DEK/KEK, Envelope Encryption, KMS/HSM), Digital Signatures (CAdES, XAdES, PAdES, JAdES, eIDAS, ICP-Brasil), Encryption at Rest (FDE, XTS-AES, TDE), Advanced Cryptography (Homomorphic FHE, FPE, ZKP, MPC/Threshold FROST), and Secure Transport Protocols (TLS 1.3, ECH, mTLS, QUIC, WireGuard, IPsec)."
metadata:
  type: defensive
  phase: weaponize
  tools: [openssl, step-cli, vault, cert-manager, cosign, botan, libsodium]
  mitre: [T1203, T1573, T1140]
---

# Cryptographic Engineering, PKI, Digital Signatures, and PQC Standards

This skill guides the AI to act as a **Senior Specialist in Cryptographic Engineering, PKI, and Communications Security**, covering data at rest, in transit, and in use, aligning with the **NIST**, **ISO/IEC**, **IETF RFCs**, **ETSI**, and **ICP-Brasil/eIDAS** standards.

---

## 🧭 1. Reference Standards and Specifications

- **Post-Quantum Cryptography (PQC)**: NIST FIPS 203 (ML-KEM / Kyber), FIPS 204 (ML-DSA / Dilithium), FIPS 205 (SLH-DSA / SPHINCS+), SP 800-208 (LMS / XMSS), SP 800-227 (Recommendations for KEMs and hybrid combiners). FIPS 206 (FN-DSA / FALCON) remains in development and MUST NOT be presented as final. HQC was selected as an additional code-based KEM (2025).
- **Symmetric Cryptography and Modes of Operation**: NIST SP 800-38A/D/E/F/G upd1 (GCM, XTS-AES, Key Wrap KW/KWP, Format-Preserving FF1/FF3-1; the base SP 800-38G is withdrawn and superseded by its update).
- **Key Management and Lifecycle**: NIST SP 800-57 Part 1 Rev. 5, SP 800-131A, SP 800-108 (KDF), SP 800-90A/B/C (DRBG, entropy, constructions), RFC 3394/5649.
- **Secure Transport Protocols**: RFC 9846 (TLS 1.3, which supersedes RFC 8446), RFC 9458 (Encrypted Client Hello - ECH), RFC 9000/9114 (QUIC/HTTP-3), RFC 8804 (WireGuard), RFC 7296 (IPsec IKEv2), SPIFFE/SPIRE (mTLS for workloads). Post-quantum hybrid key exchange is standardized by RFC 10024 (with terminology in RFC 9794 and the hybrid framework in RFC 9954), superseding the experimental Kyber768 code points.
- **PKI and Digital Signatures**: RFC 5280 (X.509v3 PKI), RFC 9881 (ML-DSA in X.509 and CRLs; HashML-DSA is disallowed in PKIX), RFC 8555 (ACME), ETSI EN 319 122 (CAdES), ETSI EN 319 132 (XAdES), ETSI EN 319 142 (PAdES), ETSI TS 119 182 (JAdES), RFC 3161 (TSA - Time Stamping Authority), ICP-Brasil (DOC-ICP-01/05), eIDAS 2.0 (EU Regulation 2024/1183, EUDI Wallet and zero-knowledge proofs).

---

## 💾 2. Data-at-Rest Encryption Matrix

| Layer | Algorithm / Mechanism | Application and Protection Mechanisms |
| :--- | :--- | :--- |
| **Full Disk Encryption (FDE)** | **XTS-AES-256** (IEEE 1619 / SP 800-38E) | Sector/block on NVMe/SSD through dm-crypt/LUKS2, BitLocker, and FileVault. Prevents block-level tampering. |
| **Database TDE** | **AES-256-GCM / CBC** | Transparent encryption in PostgreSQL, MariaDB, MySQL InnoDB, and Oracle tablespaces. |
| **Field-Level / App Encryption** | **AES-256-GCM** / **ChaCha20-Poly1305** | Encryption at the application layer before sending to the database, protecting against leakage from a compromised DBA. |
| **Envelope Encryption** | **DEK + KEK** (KMS / HSM) | Data encrypted locally with a Data Encryption Key (DEK); the DEK encrypted with a Key Encryption Key (KEK) in the KMS/HSM (AWS KMS, Azure Key Vault, HashiCorp Vault). |

---

## 🏛️ 3. Public Key Infrastructure (PKI) and X.509v3 Lifecycle

```
┌─────────────────────────────────────────────────────────────┐
│ 1. Offline Root CA (Air-gapped HSM, 4096-bit RSA / P-384)   │
└──────────────────────────────┬──────────────────────────────┘
                               │ Signs subordinate CAs exclusively
┌──────────────────────────────▼──────────────────────────────┐
│ 2. Intermediate / Issuing CA (Vault PKI / Step-CA / EJBCA)  │
└──────────────────────────────┬──────────────────────────────┘
                               │ Automated issuance (ACME / SCEP / EST)
┌──────────────────────────────▼──────────────────────────────┐
│ 3. End-Entity Certs (TLS Server, mTLS Client, Code Signing)  │
└─────────────────────────────────────────────────────────────┘
```

### 3.1 Essential Commands with `step-cli` and `openssl`

```bash
# Create an ephemeral Root and Intermediate CA with step-cli
step certificate create "Corporate Root CA" root-ca.crt root-ca.key --profile root-ca
step certificate create "Intermediate CA" intermediate-ca.crt intermediate-ca.key \
    --profile intermediate-ca --ca root-ca.crt --ca-key root-ca.key

# Inspect a CSR and an X.509 certificate
openssl req -in server.csr -noout -text
openssl x509 -in server.crt -noout -text -certopt no_pubkey,no_sigdump
```

---

## ✍️ 4. Digital Signature Standards and Legal Assurance

| Standard | Target Format | Technical Structure | Typical Use Cases |
| :--- | :--- | :--- | :--- |
| **CAdES** | Binaries / arbitrary | CMS (*Cryptographic Message Syntax*) | Executables, medical images, immutable logs |
| **XAdES** | XML documents | Enveloped/enveloping XML-DSig | Electronic Invoice (NF-e, NFS-e), eSocial, SPED |
| **PAdES** | PDF documents | ISO 32000-1 signature dictionary | Contracts, legal reports, electronic medical records |
| **JAdES** | JSON / REST APIs | RFC 7515 (JWS) with ETSI attributes | Open Banking, Open Insurance, federated tokens |

- **ICP-Brasil**: Types **A1** (key in software/PKCS#12, 1 year), **A3** (key on USB token/smartcard PKCS#11, up to 5 years), **A4/Cloud** (cloud HSM with MFA).
- **Long-Term Validation (LTV)**: Incorporation of a Time Stamp (TSA RFC 3161) and CRL/OCSP responses in the signature envelope (PAdES-LTV / CAdES-A).

---

## ⚛️ 5. Post-Quantum Cryptography (PQC) and FIPS Algorithms

1. **ML-KEM (FIPS 203 - Kyber)**:
   - Key Encapsulation Mechanism based on algebraic lattices (*Module-LWE*).
   - NIST security categories: ML-KEM-512 (Category 1), ML-KEM-768 (Category 3), ML-KEM-1024 (Category 5).
2. **ML-DSA (FIPS 204 - Dilithium)**:
   - Digital Signature standard based on lattices (*Module-LWE/SIS*).
   - NIST security categories: ML-DSA-44 (Category 2), ML-DSA-65 (Category 3), ML-DSA-87 (Category 5).
   - Replaces RSA and ECDSA in government PKI and PQC X.509 digital certificates.
3. **Hybrid Classical + PQC Schemes**:
   - Secure transition in TLS 1.3 combining a traditional group with a PQC KEM to guarantee confidentiality against *"Harvest Now, Decrypt Later"* attacks without breaking legacy compatibility.
   - Standardized hybrid groups: `X25519MLKEM768` (0x11EC), `SecP256r1MLKEM768` (0x11EB), `SecP384r1MLKEM1024` (0x11ED). The shared-secret combiner follows SP 800-227 (concatenate and derive via HKDF).

### 5.1 Browser WebCrypto PQC (Experimental / Limited Support)

W3C WebCrypto modern algorithm extensions (`resolved 2026-12-15`, W3C WebCrypto Modern Algorithms / PQC drafts — **experimental, limited browser support, not Baseline**) introduce client-side PQC primitives:

- **Target algorithms**: hybrid key encapsulation (`MLKEM768-X25519`) for confidentiality and `ML-DSA-65` for digital signatures.
- **Explicit key formats**: use `'raw-public'` and `'raw-seed'` formats for key import/export (avoiding ambiguous raw encodings and keeping ML-DSA/ML-KEM private keys in compact 32/64-byte seed form per FIPS 203/204).
- **Capability detection**: always probe availability with `SubtleCrypto.supports()` (feature-detected) before attempting PQC operations, and retain a classical or server-negotiated fallback.
- **Authenticated envelope headers**: bind protocol version, algorithm identifier, and recipient/context metadata into the AEAD Additional Authenticated Data (AAD) using unambiguous **length-prefixed encoding** to prevent algorithm-substitution and cross-context replay attacks.
