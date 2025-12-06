# Security Best Practices for MCP Implementation

## Overview

This document outlines security considerations for running MCP servers with code execution capabilities. Based on Anthropic's research, AI-generated code has a **43% vulnerability rate**, making robust security measures essential for production deployments.

## Critical Security Requirements

### 1. Sandboxing

**MANDATORY:** All MCP servers with code execution MUST run in isolated environments.

#### Docker Containerization

Our current implementation uses Docker for basic isolation. Enhanced security configuration:

```yaml
# docker-compose.yml (recommended)
version: '3.8'

services:
  mcp_server:
    build: ./mcp_app
    container_name: mcp_mercadona

    # Resource Limits
    mem_limit: 512m
    memswap_limit: 512m
    mem_reservation: 256m
    cpus: 0.5
    pids_limit: 100

    # Security Options
    read_only: true
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    cap_add:
      - NET_BIND_SERVICE  # Only if needed

    # Filesystem
    tmpfs:
      - /tmp:size=100M,mode=1777

    # Network Isolation
    networks:
      - mcp_network

    # Logging
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"

    # Environment
    environment:
      - PYTHONUNBUFFERED=1

    volumes:
      - ./mcp_app/logs:/app/logs  # Read-write for logs only

    stdin_open: true
    tty: false

networks:
  mcp_network:
    driver: bridge
    internal: true  # No external access unless needed
```

#### Explanation of Security Measures

| Measure | Purpose | Impact |
|---------|---------|--------|
| `mem_limit: 512m` | Prevent memory exhaustion attacks | High |
| `cpus: 0.5` | Prevent CPU exhaustion | High |
| `pids_limit: 100` | Prevent fork bombs | High |
| `read_only: true` | Prevent filesystem modifications | Critical |
| `no-new-privileges` | Prevent privilege escalation | Critical |
| `cap_drop: ALL` | Remove all Linux capabilities | Critical |
| `tmpfs: /tmp` | Provide temporary writable space | Medium |
| `internal network` | Restrict external network access | High |

### 2. Input Validation

**CRITICAL:** Validate and sanitize all inputs to prevent injection attacks.

#### Common Vulnerabilities

```python
# ❌ VULNERABLE: No validation
@mcp.tool()
def search_product(query: str) -> dict:
    # Attacker could inject: "'; DROP TABLE products; --"
    return api_client.search(query)

# ✅ SECURE: Proper validation
@mcp.tool()
def search_product(query: str) -> dict:
    # Validate input
    if not query or not isinstance(query, str):
        raise ValueError("Query must be a non-empty string")

    if len(query) > 100:
        raise ValueError("Query too long (max 100 characters)")

    # Sanitize: remove potentially dangerous characters
    allowed_chars = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 áéíóúñÁÉÍÓÚÑ-")
    sanitized_query = ''.join(c for c in query if c in allowed_chars)

    if not sanitized_query:
        raise ValueError("Query contains no valid characters")

    return api_client.search(sanitized_query)
```

#### Validation Utilities

```python
# utils/validation.py
import re
from typing import Any

class InputValidator:
    """Centralized input validation for MCP tools"""

    @staticmethod
    def validate_string(
        value: Any,
        field_name: str,
        min_length: int = 1,
        max_length: int = 100,
        pattern: str = None
    ) -> str:
        """Validate string input"""

        if not isinstance(value, str):
            raise ValueError(f"{field_name} must be a string")

        if len(value) < min_length:
            raise ValueError(f"{field_name} too short (min {min_length})")

        if len(value) > max_length:
            raise ValueError(f"{field_name} too long (max {max_length})")

        if pattern and not re.match(pattern, value):
            raise ValueError(f"{field_name} format invalid")

        return value

    @staticmethod
    def validate_integer(
        value: Any,
        field_name: str,
        min_value: int = None,
        max_value: int = None
    ) -> int:
        """Validate integer input"""

        if not isinstance(value, int):
            raise ValueError(f"{field_name} must be an integer")

        if min_value is not None and value < min_value:
            raise ValueError(f"{field_name} too small (min {min_value})")

        if max_value is not None and value > max_value:
            raise ValueError(f"{field_name} too large (max {max_value})")

        return value

    @staticmethod
    def validate_list(
        value: Any,
        field_name: str,
        min_items: int = 0,
        max_items: int = 100,
        item_type: type = None
    ) -> list:
        """Validate list input"""

        if not isinstance(value, list):
            raise ValueError(f"{field_name} must be a list")

        if len(value) < min_items:
            raise ValueError(f"{field_name} too few items (min {min_items})")

        if len(value) > max_items:
            raise ValueError(f"{field_name} too many items (max {max_items})")

        if item_type:
            for i, item in enumerate(value):
                if not isinstance(item, item_type):
                    raise ValueError(f"{field_name}[{i}] must be {item_type.__name__}")

        return value

# Usage in MCP tools
from utils.validation import InputValidator

validator = InputValidator()

@mcp.tool()
def search_product(query: str) -> dict:
    query = validator.validate_string(
        query,
        "query",
        min_length=2,
        max_length=100,
        pattern=r'^[a-zA-Z0-9\s\-áéíóúñÁÉÍÓÚÑ]+$'
    )
    return api_client.search(query)

@mcp.tool()
def get_subcategories(category_id: int) -> list:
    category_id = validator.validate_integer(
        category_id,
        "category_id",
        min_value=1,
        max_value=999999
    )
    return api_client.get_subcategories(category_id)
```

### 3. Output Sanitization

**IMPORTANT:** Validate and sanitize all outputs before sending to model or external systems.

```python
class OutputSanitizer:
    """Sanitize outputs to prevent data leaks"""

    SENSITIVE_FIELDS = ['api_key', 'token', 'password', 'secret', 'credential']

    @classmethod
    def sanitize_dict(cls, data: dict) -> dict:
        """Remove sensitive fields from dictionary"""
        sanitized = {}

        for key, value in data.items():
            # Skip sensitive fields
            if any(sensitive in key.lower() for sensitive in cls.SENSITIVE_FIELDS):
                sanitized[key] = "[REDACTED]"
                continue

            # Recursively sanitize nested dicts
            if isinstance(value, dict):
                sanitized[key] = cls.sanitize_dict(value)
            elif isinstance(value, list):
                sanitized[key] = [
                    cls.sanitize_dict(item) if isinstance(item, dict) else item
                    for item in value
                ]
            else:
                sanitized[key] = value

        return sanitized

@mcp.tool()
def get_config() -> dict:
    config = load_config()
    # Remove sensitive data before returning to model
    return OutputSanitizer.sanitize_dict(config)
```

### 4. Rate Limiting

**RECOMMENDED:** Prevent abuse and resource exhaustion.

```python
from datetime import datetime, timedelta
from collections import defaultdict

class RateLimiter:
    """Simple rate limiter for MCP tools"""

    def __init__(self, max_calls: int = 100, time_window: int = 60):
        self.max_calls = max_calls
        self.time_window = time_window  # seconds
        self.calls = defaultdict(list)

    def check_rate_limit(self, tool_name: str) -> None:
        """Check if rate limit exceeded"""
        now = datetime.now()
        cutoff = now - timedelta(seconds=self.time_window)

        # Remove old calls
        self.calls[tool_name] = [
            call_time for call_time in self.calls[tool_name]
            if call_time > cutoff
        ]

        # Check limit
        if len(self.calls[tool_name]) >= self.max_calls:
            raise RuntimeError(
                f"Rate limit exceeded for {tool_name}: "
                f"{self.max_calls} calls per {self.time_window}s"
            )

        # Record this call
        self.calls[tool_name].append(now)

# Global rate limiter
rate_limiter = RateLimiter(max_calls=100, time_window=60)

@mcp.tool()
def search_product(query: str) -> dict:
    rate_limiter.check_rate_limit("search_product")
    return api_client.search(query)
```

### 5. Audit Logging

**MANDATORY:** Log all tool executions for security monitoring.

```python
import logging
import json
from datetime import datetime
from pathlib import Path

class SecurityLogger:
    """Security-focused audit logger"""

    def __init__(self, log_dir: str = "/app/logs"):
        Path(log_dir).mkdir(parents=True, exist_ok=True)

        self.logger = logging.getLogger("mcp_security")
        self.logger.setLevel(logging.INFO)

        # Separate log files for different severity
        handlers = [
            # Audit log (all calls)
            logging.FileHandler(f"{log_dir}/audit.log"),
            # Security events
            logging.FileHandler(f"{log_dir}/security.log"),
        ]

        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )

        for handler in handlers:
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)

    def log_tool_call(
        self,
        tool_name: str,
        params: dict,
        result_status: str,
        execution_time: float,
        error: str = None
    ):
        """Log tool execution"""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "tool": tool_name,
            "params": self._sanitize_params(params),
            "status": result_status,
            "execution_time_ms": round(execution_time * 1000, 2),
            "error": error
        }

        self.logger.info(json.dumps(log_entry))

        # Log security events separately
        if result_status == "error" or error:
            self.logger.warning(f"Security event: {json.dumps(log_entry)}")

    def _sanitize_params(self, params: dict) -> dict:
        """Remove sensitive data from params"""
        return OutputSanitizer.sanitize_dict(params)

# Global security logger
security_logger = SecurityLogger()

# Decorator for automatic logging
from functools import wraps
import time

def audit_log(func):
    """Decorator to automatically log tool calls"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()

        try:
            result = func(*args, **kwargs)
            execution_time = time.time() - start_time

            security_logger.log_tool_call(
                tool_name=func.__name__,
                params=kwargs,
                result_status="success",
                execution_time=execution_time
            )

            return result

        except Exception as e:
            execution_time = time.time() - start_time

            security_logger.log_tool_call(
                tool_name=func.__name__,
                params=kwargs,
                result_status="error",
                execution_time=execution_time,
                error=str(e)
            )

            raise

    return wrapper

# Usage
@mcp.tool()
@audit_log
def search_product(query: str) -> dict:
    return api_client.search(query)
```

### 6. Network Security

**RECOMMENDED:** Restrict network access to only what's necessary.

```dockerfile
# Dockerfile with network restrictions
FROM python:3.12-slim

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Create non-root user
RUN useradd -m -u 1000 mcp_user && \
    mkdir -p /app/logs && \
    chown -R mcp_user:mcp_user /app

# Switch to non-root user
USER mcp_user

WORKDIR /app
COPY --chown=mcp_user:mcp_user src/ /app/

# Run with least privileges
CMD ["python", "mcp_server_mercadona.py"]
```

```yaml
# docker-compose.yml - Network isolation
networks:
  mcp_network:
    driver: bridge
    internal: false  # Set to true if no external access needed
    ipam:
      config:
        - subnet: 172.28.0.0/16
```

## Threat Model

### Attack Vectors

1. **Code Injection**
   - Malicious input in tool parameters
   - Mitigation: Input validation, parameterized queries

2. **Resource Exhaustion**
   - Infinite loops, memory bombs
   - Mitigation: Resource limits, timeouts

3. **Data Exfiltration**
   - Sensitive data leaked through logs or outputs
   - Mitigation: Output sanitization, audit logging

4. **Privilege Escalation**
   - Container escape, sudo abuse
   - Mitigation: Drop capabilities, non-root user, read-only filesystem

5. **Supply Chain Attacks**
   - Malicious dependencies
   - Mitigation: Pin versions, verify checksums, minimal dependencies

### Security Checklist

- [ ] **Sandboxing:** Docker container with resource limits
- [ ] **Isolation:** Read-only filesystem, minimal capabilities
- [ ] **Authentication:** Secure API key management (secrets.json)
- [ ] **Input Validation:** All tool parameters validated
- [ ] **Output Sanitization:** Sensitive fields redacted
- [ ] **Rate Limiting:** Prevent abuse and DoS
- [ ] **Audit Logging:** All tool calls logged
- [ ] **Network Isolation:** Minimal network access
- [ ] **Error Handling:** No sensitive info in error messages
- [ ] **Dependency Management:** Pinned versions, regular updates
- [ ] **Monitoring:** Resource usage, error rates, security events
- [ ] **Incident Response:** Plan for security breaches

## Monitoring and Alerting

### Key Metrics to Monitor

```python
# monitoring.py
from dataclasses import dataclass
from datetime import datetime
import psutil

@dataclass
class SecurityMetrics:
    """Security-relevant metrics"""
    timestamp: datetime
    tool_calls_per_minute: int
    error_rate: float
    avg_execution_time: float
    memory_usage_mb: float
    cpu_usage_percent: float

    def is_anomalous(self) -> bool:
        """Detect potential security issues"""

        # Unusually high call rate
        if self.tool_calls_per_minute > 100:
            return True

        # High error rate
        if self.error_rate > 0.1:  # >10% errors
            return True

        # Resource exhaustion
        if self.memory_usage_mb > 400:  # 80% of 512MB limit
            return True

        if self.cpu_usage_percent > 80:
            return True

        return False

class SecurityMonitor:
    """Monitor for security anomalies"""

    def __init__(self):
        self.metrics_history = []

    def collect_metrics(self) -> SecurityMetrics:
        """Collect current metrics"""
        # Implementation details...
        pass

    def check_for_anomalies(self):
        """Check for security anomalies"""
        current = self.collect_metrics()

        if current.is_anomalous():
            self.alert_security_team(current)

        self.metrics_history.append(current)

    def alert_security_team(self, metrics: SecurityMetrics):
        """Send alert about security anomaly"""
        # Send email, Slack notification, etc.
        logging.critical(f"Security anomaly detected: {metrics}")
```

### Log Analysis

```bash
# Monitor audit logs for suspicious activity
tail -f /app/logs/audit.log | grep -E "(error|warning|critical)"

# Count tool calls per minute
tail -f /app/logs/audit.log | \
  jq -r '.timestamp' | \
  cut -d'T' -f2 | \
  cut -d':' -f1,2 | \
  uniq -c

# Find errors
cat /app/logs/audit.log | jq 'select(.status=="error")'

# Detect rate limit violations
cat /app/logs/security.log | grep "Rate limit exceeded"
```

## Incident Response

### Security Incident Procedure

1. **Detection:** Monitoring alerts or log analysis reveals anomaly
2. **Containment:** Kill container, isolate network
3. **Investigation:** Analyze logs, identify attack vector
4. **Remediation:** Patch vulnerability, update validation
5. **Recovery:** Deploy fixed version with enhanced monitoring
6. **Post-Mortem:** Document incident, update procedures

### Emergency Commands

```bash
# Stop MCP container immediately
docker stop mcp_mercadona

# View recent security logs
docker logs mcp_mercadona --tail 100 | grep -i "error\|warning"

# Export logs for analysis
docker cp mcp_mercadona:/app/logs ./incident_logs/

# Restart with enhanced logging
docker-compose up -d --force-recreate
```

## Regular Security Maintenance

### Weekly
- [ ] Review audit logs for anomalies
- [ ] Check resource usage trends
- [ ] Verify rate limiters functioning

### Monthly
- [ ] Update dependencies (security patches)
- [ ] Review and test backup/recovery procedures
- [ ] Security training for team

### Quarterly
- [ ] Penetration testing
- [ ] Security audit of code changes
- [ ] Update threat model
- [ ] Review incident response plan

## References

- [Anthropic: Code execution with MCP](https://www.anthropic.com/engineering/code-execution-with-mcp) - 43% AI code vulnerability rate
- [OWASP Top 10](https://owasp.org/www-project-top-ten/)
- [Docker Security Best Practices](https://docs.docker.com/engine/security/)
- [CIS Docker Benchmark](https://www.cisecurity.org/benchmark/docker)

---

**Remember:** Security is not a one-time configuration but an ongoing process. Regular monitoring, updates, and training are essential for maintaining a secure MCP deployment.
