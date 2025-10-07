# Contributing to Cisco Monitoring Stack

Thank you for your interest in contributing to the Cisco Monitoring Stack! This document provides guidelines and instructions for contributing to this project.

## 📋 Table of Contents

- [Code of Conduct](#code-of-conduct)
- [How Can I Contribute?](#how-can-i-contribute)
- [Development Setup](#development-setup)
- [Coding Guidelines](#coding-guidelines)
- [Submitting Changes](#submitting-changes)
- [Testing Guidelines](#testing-guidelines)

## 🤝 Code of Conduct

By participating in this project, you agree to maintain a respectful and inclusive environment for all contributors.

### Our Standards

- **Be respectful** of differing viewpoints and experiences
- **Accept constructive criticism** gracefully
- **Focus on what's best** for the community and project
- **Show empathy** towards other community members

## 🎯 How Can I Contribute?

### Reporting Bugs

Before creating a bug report, please check existing issues to avoid duplicates.

**When reporting a bug, include:**

- **Clear title** describing the issue
- **Detailed description** of the problem
- **Steps to reproduce** the issue
- **Expected behavior** vs actual behavior
- **Environment details**:
  - OS and version
  - Docker version
  - Docker Compose version
  - Cisco device types and versions
- **Logs and error messages**
- **Screenshots** if applicable

**Example Bug Report:**

```markdown
## Bug: vManage authentication fails after 2 minutes

**Description:**
The SD-WAN collectors lose authentication to vManage after approximately 2 minutes of operation.

**Steps to Reproduce:**
1. Deploy the stack with valid vManage credentials
2. Monitor logs: `docker-compose logs -f sdwan`
3. Wait 2-3 minutes
4. Observe authentication errors

**Expected Behavior:**
Authentication should remain valid for the session duration.

**Environment:**
- OS: Ubuntu 22.04
- Docker: 24.0.5
- vManage: 20.9.2

**Logs:**
```
Login failed after 3 attempts: HTTP 401: Unauthorized
```
```

### Suggesting Enhancements

Enhancement suggestions are welcome! Please include:

- **Clear title** and description
- **Use case** - why is this enhancement needed?
- **Expected behavior** - how should it work?
- **Examples** - mockups, code snippets, or similar features in other projects

### Adding New Features

Before starting work on a new feature:

1. **Check existing issues** and pull requests
2. **Create an issue** to discuss the feature
3. **Wait for feedback** from maintainers
4. **Fork and implement** once approved

## 🛠️ Development Setup

### Prerequisites

- Git
- Docker and Docker Compose
- Python 3.13+ (for local testing)
- Access to Cisco devices or DevNet sandbox

### Setting Up Your Development Environment

1. **Fork the repository** on GitHub

2. **Clone your fork:**

   ```bash
   git clone https://github.com/YOUR-USERNAME/cisco-monitoring-stack.git
   cd cisco-monitoring-stack
   ```

3. **Add upstream remote:**

   ```bash
   git remote add upstream https://github.com/Swaeltjie/cisco-monitoring-stack.git
   ```

4. **Create a branch for your changes:**

   ```bash
   git checkout -b feature/your-feature-name
   # or
   git checkout -b fix/your-bug-fix
   ```

5. **Set up environment:**

   ```bash
   cp .env.example .env
   # Edit .env with your test credentials
   ```

6. **Start the stack:**

   ```bash
   sudo ./deploy_monitoring_stack.sh
   ```

### Development Workflow

1. **Make your changes** in your feature branch
2. **Test locally** using the stack
3. **Commit with clear messages** (see guidelines below)
4. **Push to your fork**
5. **Create a pull request**

## 📝 Coding Guidelines

### Python Code Style

- **Follow PEP 8** - Use `black` formatter and `flake8` linter
- **Type hints** - Use Python type hints where possible
- **Docstrings** - Document all functions and classes

**Example:**

```python
def get_device_data(vmanage: dict, device_id: str, headers: dict) -> tuple:
    """
    Fetch device data from vManage API.

    Args:
        vmanage: Dictionary containing vManage connection details
        device_id: System IP of the device
        headers: Authentication headers

    Returns:
        Tuple of (device_id, response_data)

    Raises:
        ConnectionError: If API request fails
    """
    pass
```

### Shell Script Style

- **ShellCheck compliant** - Run `shellcheck` on all scripts
- **Error handling** - Use `set -e` and check return codes
- **Comments** - Explain non-obvious operations
- **Quotes** - Quote all variables: `"$VARIABLE"`

### Docker Best Practices

- **Multi-stage builds** for smaller images
- **Specific tags** - Avoid `latest` in production
- **Security** - Run as non-root when possible
- **.dockerignore** - Exclude unnecessary files

### Grafana Dashboards

- **Descriptive names** - Clear panel and dashboard titles
- **Consistent styling** - Match existing dashboard themes
- **Variables** - Use templating for flexibility
- **Documentation** - Add panel descriptions

## 🔄 Submitting Changes

### Commit Message Format

Use clear, descriptive commit messages:

```
<type>: <short summary>

<detailed description>

<footer>
```

**Types:**
- `feat:` New feature
- `fix:` Bug fix
- `docs:` Documentation changes
- `style:` Code formatting (no functional changes)
- `refactor:` Code restructuring (no functional changes)
- `test:` Adding or updating tests
- `chore:` Maintenance tasks

**Example:**

```
feat: Add Cisco Nexus NXAPI collector

Implemented a new collector for Cisco Nexus switches using NXAPI.
Includes retry logic and error handling consistent with existing
collectors.

- Added nexus_collector.py with authentication module
- Updated docker-compose.yml to include nexus container
- Added Grafana dashboard for Nexus metrics
- Updated documentation in README.md

Closes #42
```

### Pull Request Process

1. **Update documentation** - README, docstrings, comments
2. **Test thoroughly** - Ensure all features work
3. **Update changelog** - Add entry to CHANGELOG.md if present
4. **Create pull request** with:
   - Clear title and description
   - Reference to related issue
   - Screenshots/examples if applicable
   - Checklist of changes

**PR Template:**

```markdown
## Description
Brief description of changes

## Related Issue
Fixes #123

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Breaking change
- [ ] Documentation update

## Testing
- [ ] Tested locally
- [ ] Added/updated tests
- [ ] Documentation updated

## Screenshots (if applicable)

## Checklist
- [ ] Code follows project style guidelines
- [ ] Self-review completed
- [ ] Comments added for complex code
- [ ] Documentation updated
- [ ] No new warnings generated
```

## 🧪 Testing Guidelines

### Manual Testing

Before submitting:

1. **Deploy the full stack** using your changes
2. **Verify all services start** successfully
3. **Check logs** for errors
4. **Test data collection** - Ensure metrics appear
5. **Verify dashboards** display data correctly
6. **Test edge cases** - Invalid credentials, network issues, etc.

### Testing Checklist

- [ ] Clean deployment works (`./deploy_monitoring_stack.sh`)
- [ ] All containers start and stay running
- [ ] No errors in logs after 5 minutes
- [ ] Grafana dashboards load and show data
- [ ] Metrics are being collected (check InfluxDB)
- [ ] Update script works (`./update_images.sh`)
- [ ] Environment variables work correctly
- [ ] Changes work on multiple OS distributions

### Testing with DevNet Sandbox

Use Cisco DevNet sandboxes for testing:

- **SD-WAN Sandbox**: [DevNet SD-WAN](https://devnetsandbox.cisco.com/)
- **ACI Sandbox**: [DevNet ACI](https://devnetsandbox.cisco.com/)

## 🎨 Adding New Collectors

### Collector Requirements

New collectors should:

1. **Use shared authentication** from `vmanage_auth.py` (or similar)
2. **Include retry logic** with exponential backoff
3. **Handle errors gracefully** with logging
4. **Use environment variables** for configuration
5. **Run continuously** with configurable interval
6. **Document metrics collected** in code comments

### Collector Template

```python
#!/usr/bin/env python3
"""
Collector for [Device Type] - [Metric Description]

Collects metrics from [device] and stores in [InfluxDB/Prometheus]
"""
import asyncio
import time
import os
from dotenv import load_dotenv
from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS

# Load environment variables
root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
dotenv_path = os.path.join(root_dir, '.env')
load_dotenv(dotenv_path)

# Configuration
DEVICE_HOST = os.getenv("DEVICE_HOST")
DEVICE_USERNAME = os.getenv("DEVICE_USERNAME")
DEVICE_PASSWORD = os.getenv("DEVICE_PASSWORD")

async def collect_metrics():
    """Main collection function"""
    # Your implementation here
    pass

if __name__ == '__main__':
    while True:
        asyncio.run(collect_metrics())
        time.sleep(60)  # Collect every 60 seconds
```

## 📊 Adding Grafana Dashboards

1. **Create dashboard** in Grafana UI
2. **Export JSON** from dashboard settings
3. **Save to** `grafana/provisioning/dashboards/`
4. **Update** `dashboards.yaml` if needed
5. **Test** provisioning on clean deployment

## 🐛 Debugging Tips

### Common Issues

**Collectors not starting:**
```bash
docker-compose logs sdwan
docker-compose exec sdwan python approute.py
```

**No data in dashboards:**
```bash
# Check InfluxDB
docker-compose exec influxdb influx
> show databases
> use default
> show measurements

# Check Prometheus
curl http://localhost:9090/api/v1/targets
```

**Authentication failures:**
```bash
# Verify credentials
cat .env | grep VMANAGE

# Test connectivity
docker-compose exec sdwan ping your-vmanage-host
```

## 🙏 Recognition

Contributors will be recognized in:

- **README.md** acknowledgments section
- **Git commit history**
- **Release notes** for significant contributions

## 📧 Getting Help

- **GitHub Issues** - For bugs and features
- **GitHub Discussions** - For questions and ideas
- **Pull Request Comments** - For code review questions

## 📜 License

By contributing, you agree that your contributions will be licensed under the same MIT License that covers this project.

---

**Thank you for contributing to the Cisco Monitoring Stack!** 🎉
