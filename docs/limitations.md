# SmartRoad Limitations & Future Work

## Prototype Limitations

### 1. Transport Security
| Limitation | Impact | Mitigation |
|------------|--------|------------|
| No TLS/HTTPS | Plaintext credentials, readings in transit | Deploy behind TLS termination proxy |
| No certificate pinning | MITM possible on device channel | Implement mTLS for device connections |
| In-memory rate limiting | Not distributed, resets on restart | Redis-backed distributed rate limiter |

### 2. Key Management
| Limitation | Impact | Mitigation |
|------------|--------|------------|
| Keys in environment variables | Process memory exposure, no rotation | HSM/cloud KMS (AWS KMS, HashiCorp Vault) |
| No key rotation | Long-term key compromise risk | Automated 90-day rotation with versioning |
| Single MASTER_KEY | Blast radius if compromised | Per-tenant/per-road key hierarchy |
| No key derivation | All keys from single source | HKDF with context-specific salts |

### 3. Data Storage
| Limitation | Impact | Mitigation |
|------------|--------|------------|
| SQLite single-file | No replication, single point of failure | PostgreSQL with streaming replication |
| No automated backups | Data loss on disk failure | WAL-G / pgBackRest with encryption |
| File permissions only | OS-level access control insufficient | Transparent data encryption (TDE) |
| No audit log immutability | Admin can modify/delete logs | Append-only storage, WORM, blockchain anchoring |

### 4. Authentication & Authorization
| Limitation | Impact | Mitigation |
|------------|--------|------------|
| No MFA | Credential theft = full access | TOTP/WebAuthn for admin/operator |
| Session tokens in memory | Lost on restart, no invalidation | Redis-backed sessions with revocation list |
| No password policy | Weak passwords possible | Enforce complexity, breached password check |
| No account lockout | Brute force feasible | Exponential backoff, CAPTCHA after N failures |
| Device secrets never rotate | Long-lived compromise window | Automated rotation with grace period |

### 5. Device Security
| Limitation | Impact | Mitigation |
|------------|--------|------------|
| No device attestation | Software clones possible | TPM-based attestation, hardware roots of trust |
| No firmware signing | Malicious firmware updates | Signed OTA updates with rollback protection |
| Static device identities | Tracking, correlation | Pseudonymous rotating identifiers |
| No secure element | Secrets extractable from device | HSM/TEE for key storage on device |

### 6. Network & Infrastructure
| Limitation | Impact | Mitigation |
|------------|--------|------------|
| Single API instance | No HA, no horizontal scaling | Kubernetes deployment with HPA |
| No service mesh | No mTLS, no traffic policies | Istio/Linkerd for zero-trust networking |
| No WAF | OWASP Top 10 exposure | ModSecurity/Cloudflare WAF |
| No DDoS protection | Availability risk | Cloud provider DDoS mitigation |
| No network segmentation | Lateral movement risk | VPC, security groups, zero-trust |

### 7. Monitoring & Operations
| Limitation | Impact | Mitigation |
|------------|--------|------------|
| No structured logging | Debugging difficult | JSON logs, correlation IDs, OpenTelemetry |
| No metrics export | No observability | Prometheus/Grafana dashboards |
| No alerting | Incident detection delayed | PagerDuty/Alertmanager rules |
| No distributed tracing | Cross-service latency invisible | Jaeger/Zipkin integration |
| No SIEM integration | Security events not correlated | Splunk/Elastic/Sentinel connector |

### 8. Compliance & Legal
| Limitation | Impact | Mitigation |
|------------|--------|------------|
| GDPR only baseline | Other regulations unaddressed | CCPA, NIS2, ISO 27001 mapping |
| No data processing agreements | Vendor risk unmanaged | DPA with all subprocessors |
| No retention schedule doc | Legal defensibility weak | Formal records retention policy |
| No breach notification flow | 72hr GDPR requirement untested | Automated incident response playbook |

### 9. Functional Limitations
| Limitation | Impact | Future Work |
|------------|--------|-------------|
| Advisory-only (no control) | Cannot change signals, dispatch | Integration with UTMC/SCOOT systems |
| Single traffic strategy | No ML, no adaptive thresholds | ML-based congestion prediction |
| No incident management | Manual process only | Automated incident creation, escalation |
| No historical analytics | Trend analysis limited | Data warehouse, BI dashboards |
| No multi-tenancy | Single authority only | Regional/highway authority support |
| Weather non-critical | No correlation with traffic | Weather-aware threshold adjustment |

### 10. Testing Gaps
| Gap | Risk | Action |
|-----|------|--------|
| No integration tests | Service contracts unverified | Contract testing (Pact) |
| No E2E tests | User flows unvalidated | Playwright test suite |
| No chaos engineering | Resilience unknown | Litmus/Gremlin experiments |
| No load testing | Performance baseline missing | k6/Locust scenarios |
| No penetration testing | Vulnerabilities unknown | Annual third-party pentest |
| No dependency scanning | Supply chain risk | Snyk/Dependabot in CI |

## Recommended Roadmap

### Phase 1: Production Hardening (1-2 months)
1. TLS termination + mTLS for devices
2. PostgreSQL migration with replication
3. Redis for sessions, rate limiting, caching
4. HSM/KMS integration for key management
5. Structured logging + Prometheus metrics
6. Basic alerting (error rate, auth failures, disk space)

### Phase 2: Security Enhancement (2-3 months)
1. MFA for all human users
2. Device attestation + certificate-based auth
3. Automated key rotation (90 days)
4. WAF deployment
5. Penetration test + remediation
6. SIEM integration for audit events

### Phase 3: Operational Excellence (2-3 months)
1. Kubernetes deployment with GitOps
2. Service mesh (mTLS, traffic policies)
3. Distributed tracing (OpenTelemetry)
4. Chaos engineering baseline
5. Load testing + capacity planning
6. Automated backup + disaster recovery test

### Phase 4: Functional Expansion (3-6 months)
1. ML-based traffic prediction
2. Incident management workflow
3. Multi-tenancy for regional authorities
4. UTMC/SCOOT integration for signal control
5. Historical analytics platform
6. Mobile app for field operators

## Advisory-Only Boundary

**Critical Design Decision**: SmartRoad generates *advisories only* - it does not control traffic signals, variable message signs, or dispatch emergency services.

### Why Advisory-Only?
1. **Safety**: Automated control requires SIL-3/4 certification
2. **Liability**: Human-in-the-loop for operational decisions
3. **Regulatory**: Traffic management governed by highways authorities
4. **Fail-safe**: System degradation → human operators retain control

### Integration Points for Control Systems
- **UTMC/SCOOT**: Export advisories via DATEX II / UTMC XML
- **VMS**: Publish to message sign controllers via NTCIP
- **Emergency Services**: Webhook/integration for incident notification
- **Connected Vehicles**: C-ITS DENM/IVIM message broadcast

## Known Issues Tracking

| ID | Component | Issue | Severity | Status |
|----|-----------|-------|----------|--------|
| LIM-001 | API | No health check endpoint for load balancer | Low | Backlog |
| LIM-002 | Dashboard | No real-time updates (polling only) | Medium | Backlog |
| LIM-003 | CLI | No config file support (env only) | Low | Backlog |
| LIM-004 | Weather | No fallback provider if Open-Meteo down | Low | Backlog |
| LIM-005 | Retention | Archive summaries not implemented (stub) | Medium | In Progress |
| LIM-006 | Auth | Session token not JWT (no stateless verify) | Medium | Backlog |
| LIM-007 | Pipeline | Rate limiting not tested in integration | Medium | Backlog |

## Conclusion

SmartRoad demonstrates a **defense-in-depth** security architecture suitable for a prototype. The 7-stage pipeline, immutable domain models, strategy-pattern engine, and comprehensive audit logging provide a solid foundation.

**Production readiness requires**: TLS, HSM, PostgreSQL, HA deployment, MFA, key rotation, monitoring, and third-party security assessment.

> "A successful local prototype is not, by itself, evidence of production readiness." — Plan.md §14.4