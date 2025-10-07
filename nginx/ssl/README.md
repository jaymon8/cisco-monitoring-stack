# SSL Certificates

This directory should contain your SSL/TLS certificates and private keys for HTTPS access.

## ⚠️ Security Warning

**NEVER commit private keys (.key files) to version control!**

All certificate and key files in this directory are ignored by Git for security reasons.

## Adding Your Certificates

1. Place your SSL certificate files in this directory:
   - `your-domain.crt` - SSL certificate
   - `your-domain.key` - Private key
   - `your-domain-bundle.crt` - Certificate chain (if applicable)

2. Update the nginx configuration (`nginx/nginx.conf`) to reference your certificate files:
   ```nginx
   ssl_certificate /etc/nginx/ssl/your-domain.crt;
   ssl_certificate_key /etc/nginx/ssl/your-domain.key;
   ```

3. Restart the nginx service:
   ```bash
   docker-compose restart nginx
   ```

## Generating Self-Signed Certificates (Development Only)

For testing/development environments, you can generate self-signed certificates:

```bash
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout nginx/ssl/selfsigned.key \
  -out nginx/ssl/selfsigned.crt \
  -subj "/C=US/ST=State/L=City/O=Organization/CN=localhost"
```

**Note:** Self-signed certificates should **never** be used in production!

## Production Certificates

For production environments, obtain certificates from:
- [Let's Encrypt](https://letsencrypt.org/) (Free, automated)
- Commercial Certificate Authorities (Digicert, GlobalSign, etc.)
- Your organization's internal CA

## File Permissions

Ensure proper permissions for security:
```bash
chmod 644 nginx/ssl/*.crt
chmod 600 nginx/ssl/*.key
```

## Troubleshooting

If you encounter SSL errors:
1. Verify certificate and key files exist
2. Check file permissions
3. Validate certificate: `openssl x509 -in your-domain.crt -text -noout`
4. Verify key matches certificate:
   ```bash
   openssl x509 -noout -modulus -in your-domain.crt | openssl md5
   openssl rsa -noout -modulus -in your-domain.key | openssl md5
   # The MD5 hashes should match
   ```
