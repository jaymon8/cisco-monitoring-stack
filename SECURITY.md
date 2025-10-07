# Security Policy

## 🔒 Security Overview

This document outlines security best practices, configurations, and policies for the Cisco Monitoring Stack.

## Reporting Security Vulnerabilities

If you discover a security vulnerability, please report it by:

1. **DO NOT** create a public GitHub issue
2. Email the maintainers directly or use GitHub Security Advisories
3. Include:
   - Description of the vulnerability
   - Steps to reproduce
   - Potential impact
   - Suggested fix (if any)

## Security Features

### 1. Credential Management

✅ **Environment Variables**
- All credentials are stored in `.env` file (never committed to Git)
- Use strong, unique passwords for each service
- Rotate credentials regularly

✅ **Supported Credentials**
```bash
# InfluxDB
INFLUXDB_INIT_PASSWORD=<strong-password>
INFLUXDB_INIT_ADMIN_TOKEN=<secure-token>

# Grafana
GF_SECURITY_ADMIN_PASSWORD=<strong-password>

# Cisco vManage
VMANAGE_USERNAME=<username>
VMANAGE_PASSWORD=<strong-password>

# Cisco ACI (Optional)
ACI_APIC_USERNAME=<username>
ACI_APIC_PASSWORD=<strong-password>
```

### 2. SSL/TLS Configuration

#### SSL Certificate Verification

⚠️ **Production Recommendation**: Always enable SSL verification in production

```bash
# In .env file
VMANAGE_VERIFY_SSL=true  # Enable SSL verification for vManage
ACI_VERIFY_SSL=true      # Enable SSL verification for ACI
```

**Self-Signed Certificates (Development Only)**
```bash
VMANAGE_VERIFY_SSL=false  # Disable for self-signed certs
ACI_VERIFY_SSL=false
```

When SSL verification is disabled, the application logs security warnings.

#### HTTPS for Web Services

Configure SSL certificates in `nginx/ssl/`:
- See `nginx/ssl/README.md` for instructions
- Never commit private keys (`.key` files) to Git
- Use Let's Encrypt for free, automated certificates

### 3. Network Security

#### Container Network Isolation
- Services run in isolated Docker networks
- Only necessary ports are exposed
- Use Nginx as reverse proxy for all external access

#### Exposed Ports
```yaml
# Default port mappings (configure in docker-compose.yml)
- 80/443: Nginx (HTTPS access)
- 3000: Grafana (behind Nginx)
- 9090: Prometheus (behind Nginx)
- 8086: InfluxDB (direct access for collectors)
```

#### Firewall Recommendations
```bash
# Allow only necessary ports
ufw allow 80/tcp
ufw allow 443/tcp
ufw enable

# Block direct access to internal ports from external networks
# Configure in your cloud provider's security groups
```

### 4. Docker Security

#### Running as Non-Root User

Custom collector containers run as non-root user `collector` (UID 1001):
```dockerfile
RUN useradd -r -u 1001 -g collector collector
USER collector
```

#### Resource Limits

Resource limits prevent DoS attacks:
```yaml
deploy:
  resources:
    limits:
      cpus: '1.0'
      memory: 512M
    reservations:
      cpus: '0.5'
      memory: 256M
```

#### Security Scanning

The CI/CD pipeline includes:
- Trivy vulnerability scanning
- Python dependency checking (Safety)
- ShellCheck for bash scripts
- Docker image scanning

### 5. Dependency Management

#### Pinned Versions

`scripts/requirements.txt` pins to secure versions:
```txt
aiohttp>=3.12.14      # No known vulnerabilities
requests>=2.32.4      # No known vulnerabilities
urllib3>=2.5.0        # No known vulnerabilities
```

#### Regular Updates
```bash
# Update dependencies regularly
pip list --outdated
pip install --upgrade <package>

# Check for vulnerabilities
pip install safety
safety check -r scripts/requirements.txt
```

### 6. Logging and Monitoring

#### Structured Logging

All Python scripts use structured logging:
```python
import logging

logger = logging.getLogger(__name__)
logger.info("Operation completed")
logger.warning("SSL verification disabled")
logger.error("Authentication failed")
```

#### Log Levels
- `INFO`: Normal operations
- `WARNING`: Security warnings (SSL disabled, etc.)
- `ERROR`: Failures requiring attention

#### Security Warnings

When SSL verification is disabled, you'll see:
```
WARNING - SSL certificate verification is DISABLED.
This is insecure and should only be used with self-signed certificates.
Set VMANAGE_VERIFY_SSL=true in .env to enable verification.
```

### 7. Access Control

#### Grafana Authentication

Default: admin / configured password

**Recommendations:**
1. Change default password immediately
2. Enable LDAP/OAuth for SSO
3. Configure role-based access control (RBAC)
4. Enable audit logging

```bash
# In .env
GF_SECURITY_ADMIN_PASSWORD=<strong-unique-password>
GF_AUTH_ANONYMOUS_ENABLED=false
```

#### InfluxDB Authentication

Token-based authentication:
```bash
# In .env
INFLUXDB_INIT_ADMIN_TOKEN=<long-random-token>
```

Generate strong tokens:
```bash
openssl rand -base64 32
```

### 8. Backup and Recovery

#### Critical Data
- InfluxDB data: `/var/lib/influxdb2`
- Grafana dashboards: `/var/lib/grafana`
- Prometheus data: `/prometheus`

#### Backup Strategy
```bash
# Backup InfluxDB
docker exec influxdb influx backup /backups/$(date +%Y%m%d)

# Backup Grafana
docker exec grafana grafana-cli admin export /backups/grafana-$(date +%Y%m%d).json

# Backup .env file (encrypted!)
gpg -c .env
```

#### Restore
```bash
# Restore InfluxDB
docker exec influxdb influx restore /backups/20250107

# Restore Grafana
docker exec grafana grafana-cli admin import /backups/grafana-20250107.json
```

## Security Checklist

Before deploying to production:

- [ ] Change all default passwords in `.env`
- [ ] Enable SSL verification (`VMANAGE_VERIFY_SSL=true`, `ACI_VERIFY_SSL=true`)
- [ ] Configure valid SSL certificates in `nginx/ssl/`
- [ ] Review and configure firewall rules
- [ ] Enable Grafana authentication (disable anonymous access)
- [ ] Set up automated backups
- [ ] Configure log retention and monitoring
- [ ] Review exposed ports in `docker-compose.yml`
- [ ] Enable Docker resource limits
- [ ] Set up security scanning in CI/CD
- [ ] Document incident response procedures
- [ ] Enable audit logging for Grafana and InfluxDB

## Security Updates

### Automated Updates

```bash
# Update Docker images safely
./update_images.sh

# Updates include security patches from:
# - Grafana
# - Prometheus
# - InfluxDB
# - Nginx
```

### Monitoring Security Advisories

Subscribe to security advisories for:
- [Grafana Security](https://grafana.com/security/)
- [Prometheus Security](https://prometheus.io/docs/operating/security/)
- [InfluxDB Security](https://www.influxdata.com/legal/security-disclosure/)
- [Nginx Security](https://nginx.org/en/security_advisories.html)

## Compliance Considerations

### Data Protection
- Monitor network traffic data contains sensitive information
- Implement data retention policies
- Consider GDPR/CCPA requirements for IP address logging

### Encryption
- At rest: Configure InfluxDB encryption
- In transit: Use HTTPS/TLS for all connections

### Audit Logging
- Enable Grafana audit logs
- Monitor InfluxDB query logs
- Review Nginx access logs regularly

## Incident Response

If a security incident occurs:

1. **Isolate**: Stop affected containers immediately
   ```bash
   docker-compose down
   ```

2. **Assess**: Review logs for scope of breach
   ```bash
   docker-compose logs > incident-$(date +%Y%m%d).log
   ```

3. **Contain**: Rotate all credentials
   ```bash
   # Update all passwords and tokens in .env
   # Regenerate SSL certificates if compromised
   ```

4. **Recover**: Restore from known-good backup

5. **Post-Mortem**: Document incident and update procedures

## Additional Resources

- [Docker Security Best Practices](https://docs.docker.com/engine/security/)
- [OWASP Docker Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Docker_Security_Cheat_Sheet.html)
- [CIS Docker Benchmark](https://www.cisecurity.org/benchmark/docker)
- [NIST Cybersecurity Framework](https://www.nist.gov/cyberframework)

## Contact

For security concerns, contact:
- GitHub Security Advisories: [Create Advisory](https://github.com/Swaeltjie/cisco-monitoring-stack/security/advisories)
- Email: [Maintainer contact information]

---

**Last Updated**: 2025-10-07
**Version**: 1.0
