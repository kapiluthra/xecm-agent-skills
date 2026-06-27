---
name: otcs-certificate-deployment
description: SSL/TLS certificate rotation patterns for OpenText Content Management and xECM servers — chain validation, keystore updates, service restart order, and smoke tests.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, otcs, xecm, ssl, tls, certificates, security, operations]
---

# OpenText Content Management Certificate Deployment

## Trigger

Load this skill when:
- Certificate expiry warnings are appearing for OTCS or xECM components
- Replacing an HTTPS certificate on any OTCS/xECM server
- Configuring mutual TLS between OTCS components
- Post-upgrade HTTPS configuration is needed
- SSL handshake errors are occurring between OTCS components

## Overview

OpenText Content Management deployments typically involve multiple server tiers (web/load balancer, application server, database, search engine) each with their own certificate stores. A certificate rotation that misses one tier or gets the chain order wrong causes partial failures that are difficult to diagnose. This skill provides a generic, vendor-agnostic pattern for safe certificate deployment — no client-specific hostnames or environments are referenced.

## Key Concepts

### Certificate Chain Hierarchy

A complete chain contains three components — all must be installed in the correct order:

```
Root CA Certificate        (trusted by OS/browser)
    └── Intermediate CA Certificate
            └── Server (leaf) Certificate   ← issued for your hostname
```

**Critical:** The server certificate must be accompanied by the full intermediate chain when sent to clients. A chain that terminates at the intermediate (omitting root) is the correct server-side configuration — the root CA is trusted by the OS trust store, not sent over the wire.

### OTCS Certificate Touch Points

| Component | Certificate store | Restart required |
|---|---|---|
| IIS / Apache web frontend | Windows Certificate Store (IIS) or PEM files (Apache) | Yes — web service |
| OTCS application server | Java KeyStore (JKS) or PKCS#12 | Yes — OTCS service |
| OTSE (search engine) | Java KeyStore or PEM | Yes — OTSE service |
| SQL Server | Windows Certificate Store | No — SQL Server picks up on next connection |
| Load balancer / reverse proxy | Platform-specific | Yes — LB service or reload |

### Service Restart Order

Restart components in this order to avoid cascading connection failures during rollout:

1. Database (if certificate changed)
2. OTSE (search engine)
3. OTCS application server
4. Web frontend / IIS / Apache
5. Load balancer / reverse proxy

Reverse this order for shutdown before replacement.

## Patterns

### Pattern: Certificate Validation Before Deployment

Always validate the certificate chain before deploying:

```bash
# Verify chain integrity and expiry using openssl
openssl verify -CAfile chain.pem server.crt

# Check certificate details (expiry, SANs, issuer)
openssl x509 -in server.crt -text -noout | grep -E "Subject:|DNS:|Not After"

# Test the full TLS handshake against the target host (after deployment)
openssl s_client -connect otcs.example.com:443 -showcerts </dev/null 2>/dev/null \
    | openssl x509 -noout -dates
```

### Pattern: IIS Certificate Binding (Windows)

```powershell
# Import certificate to Windows Certificate Store
$cert = Import-PfxCertificate `
    -FilePath "C:\certs\server.pfx" `
    -CertStoreLocation "Cert:\LocalMachine\My" `
    -Password (ConvertTo-SecureString "pfx-password" -AsPlainText -Force)

$thumbprint = $cert.Thumbprint

# Bind certificate to IIS HTTPS site (replace site name as appropriate)
Import-Module WebAdministration
$binding = Get-WebBinding -Name "Default Web Site" -Protocol https
$binding.AddSslCertificate($thumbprint, "my")

Write-Host "Certificate $thumbprint bound to Default Web Site on port 443"
```

### Pattern: Java KeyStore Update (OTCS / OTSE)

```bash
# Export certificate + chain to PKCS#12
openssl pkcs12 -export \
    -in server.crt \
    -inkey server.key \
    -certfile chain.pem \
    -out keystore.p12 \
    -name "otcs-server" \
    -passout pass:changeit

# Import PKCS#12 into JKS (Java KeyStore)
keytool -importkeystore \
    -deststorepass changeit \
    -destkeypass changeit \
    -destkeystore /opt/otcs/config/keystore.jks \
    -srckeystore keystore.p12 \
    -srcstoretype PKCS12 \
    -srcstorepass changeit \
    -alias otcs-server \
    -noprompt

# Verify import
keytool -list -keystore /opt/otcs/config/keystore.jks -storepass changeit -alias otcs-server
```

### Pattern: Smoke Tests After Rotation

```python
import ssl
import socket
from datetime import datetime, timezone

def smoke_test_tls(hostname: str, port: int = 443) -> dict:
    ctx = ssl.create_default_context()
    with socket.create_connection((hostname, port), timeout=10) as sock:
        with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
            cert = ssock.getpeercert()

    not_after = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(
        tzinfo=timezone.utc
    )
    days_remaining = (not_after - datetime.now(timezone.utc)).days

    san_entries = [v for _, v in cert.get("subjectAltName", [])]

    return {
        "hostname": hostname,
        "port": port,
        "tls_version": ssock.version(),
        "cipher": ssock.cipher()[0],
        "expiry": not_after.isoformat(),
        "days_remaining": days_remaining,
        "sans": san_entries,
        "hostname_match": any(hostname in san for san in san_entries),
        "expiry_ok": days_remaining > 30,
    }
```

### Pattern: Automated Expiry Monitoring

```python
import smtplib
from email.message import EmailMessage

ALERT_THRESHOLD_DAYS = 30

def check_and_alert(hosts: list[tuple[str, int]], alert_email: str, smtp_host: str):
    for hostname, port in hosts:
        result = smoke_test_tls(hostname, port)
        if result["days_remaining"] < ALERT_THRESHOLD_DAYS:
            msg = EmailMessage()
            msg["Subject"] = f"Certificate expiry warning: {hostname}"
            msg["From"] = "monitoring@example.com"
            msg["To"] = alert_email
            msg.set_content(
                f"Certificate for {hostname}:{port} expires in "
                f"{result['days_remaining']} days ({result['expiry']}).\n"
                f"SANs: {', '.join(result['sans'])}"
            )
            with smtplib.SMTP(smtp_host) as smtp:
                smtp.send_message(msg)
```

### Pattern: Pre-Rotation Checklist

Before rotating certificates in a production OTCS environment:

```
[ ] New certificate obtained and chain validated (openssl verify)
[ ] SANs cover all hostnames/aliases used (including internal FQDNs)
[ ] Certificate expiry > 365 days from today
[ ] Keystore/PFX password stored in secrets manager (not in files or scripts)
[ ] Maintenance window scheduled and stakeholders notified
[ ] Backup of current keystores taken
[ ] Rollback plan documented (old certificate + keystores available)
[ ] Smoke test script ready
[ ] Monitoring alert thresholds set to 30+ days for early warning
```

## Error Handling

| Error | Meaning | Resolution |
|---|---|---|
| `SSL: CERTIFICATE_VERIFY_FAILED` | Chain incomplete or root not trusted | Ensure intermediate CA is included in chain; check OS trust store |
| `SSL: WRONG_VERSION_NUMBER` | TLS version mismatch (e.g., TLS 1.0 vs 1.3) | Align TLS version settings between client and server |
| `certificate has expired` | Certificate not rotated in time | Emergency rotation — follow this pattern |
| `hostname mismatch` | Certificate SAN does not cover the requested hostname | Re-issue certificate with correct SANs |
| Keystore `alias not found` | Wrong alias name in configuration | Verify alias with `keytool -list` and update config |

## Common Pitfalls

- **Forgetting the intermediate chain:** A leaf certificate without intermediates causes validation failures for clients that don't cache intermediates (common in automated API clients and Java apps).
- **PFX password in scripts:** Never store PFX or keystore passwords in shell scripts or code. Use environment variables or a secrets manager.
- **Mismatched restart order:** Restarting OTCS before OTSE causes OTCS to fail on startup while trying to connect to OTSE with the new certificate. Follow the restart order above.
- **Internal hostname SANs:** OTCS components often communicate over internal hostnames (not the public FQDN). Ensure the SAN list includes all internal FQDNs used for inter-service communication.
- **Java JKS vs PKCS#12:** Modern Java supports PKCS#12 directly. Prefer PKCS#12 (`.p12`/`.pfx`) over legacy JKS (`.jks`) for new installations — it's the Java standard from Java 9 onwards.

## Related Skills

- [otcs-rest-api](../otcs-rest-api/SKILL.md) — authenticating to OTCS after certificate rotation
- [otcs-index-health](../otcs-index-health/SKILL.md) — verifying OTSE connectivity after certificate changes
