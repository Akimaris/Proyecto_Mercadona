# MCP Best Practices for Proyecto Mercadona

This document outlines best practices for implementing Model Context Protocol (MCP) based on Anthropic's official engineering guidance. These practices help build more efficient, secure, and scalable AI agents.

## Table of Contents

1. [Overview](#overview)
2. [Code Execution with MCP](#code-execution-with-mcp)
3. [Token Efficiency](#token-efficiency)
4. [Security Best Practices](#security-best-practices)
5. [Tool Discovery and Management](#tool-discovery-and-management)
6. [Privacy-Preserving Operations](#privacy-preserving-operations)
7. [Architecture Patterns](#architecture-patterns)
8. [Trade-offs and Considerations](#trade-offs-and-considerations)

## Overview

Code execution with MCP enables agents to interact with MCP servers more efficiently by:
- Loading tools on demand
- Filtering data before it reaches the model
- Executing complex logic in a single step

**Key Benefits:**
- **98.7% reduction in token consumption** (150,000 → 2,000 tokens in complex workflows)
- **60% faster execution** in multi-tool workflows
- **Better context utilization** by keeping intermediate results in execution environment

## Code Execution with MCP

### Progressive Tool Loading

Instead of loading all tool definitions upfront, agents can:
1. Explore the generated filesystem
2. List available servers
3. Read specific tool modules only when needed

This shifts tool catalogs from the model context into code, dramatically reducing token usage.

### Context-Efficient Data Handling

**Best Practice:** Keep intermediate results in the execution environment by default.

```python
# ✅ GOOD: Only return necessary data to the model
def search_products(query: str) -> dict:
    """Search products and return only essential information"""
    results = api_client.search(query)

    # Filter data before returning to model
    return {
        "count": len(results),
        "top_products": [
            {
                "name": product["name"],
                "price": product["price"],
                "id": product["id"]
            }
            for product in results[:5]  # Limit to top 5
        ]
    }

# ❌ BAD: Returning full raw API response
def search_products_bad(query: str) -> dict:
    results = api_client.search(query)
    return results  # May contain 100+ products with all metadata
```

### Single-Step Complex Operations

**Best Practice:** Combine multiple operations into one tool call when appropriate.

```python
@mcp.tool()
def create_optimized_cart(recipe: str, budget: float) -> dict:
    """
    Single tool that:
    1. Analyzes recipe for ingredients
    2. Searches for products
    3. Filters by budget
    4. Selects cheapest options
    5. Creates cart

    This is more efficient than exposing each step as separate tools.
    """
    ingredients = parse_recipe(recipe)
    products = []

    for ingredient in ingredients:
        matches = search_product(ingredient)
        cheapest = find_cheapest(matches, budget)
        products.append(cheapest)

    return create_cart(products)
```

## Token Efficiency

### When Tool Definitions Consume Too Many Tokens

**Symptoms:**
- Multiple MCP servers connected
- Large number of tools (20+)
- Complex tool schemas
- Reduced agent efficiency

**Solutions:**

1. **Use Tool Discovery** (defer_loading)
2. **Consolidate Related Tools** into higher-level operations
3. **Return Minimal Data** from tool calls
4. **Use Tool Search Tool** for dynamic discovery

### Measuring Token Efficiency

**Before optimization:**
```
Tool definitions: ~10,000 tokens
Tool results: ~140,000 tokens
Total: ~150,000 tokens
```

**After optimization with code execution:**
```
Tool definitions: ~500 tokens (deferred)
Tool results: ~1,500 tokens (filtered)
Total: ~2,000 tokens (98.7% reduction)
```

## Security Best Practices

### Sandboxing Requirements

**CRITICAL:** Running agent-generated code requires secure execution environment.

**Required Security Measures:**
1. **Sandboxing:** Isolate code execution (Docker containers, VMs)
2. **Resource Limits:** CPU, memory, network, disk I/O limits
3. **Monitoring:** Log all execution, detect anomalies
4. **Timeout Controls:** Prevent infinite loops

**Current Implementation:**
```dockerfile
# Our Docker container provides basic sandboxing
FROM python:3.12-slim

# Add resource limits in docker-compose.yml
# memory: 512M
# cpus: 0.5
```

**Recommended Enhancements:**
```yaml
# docker-compose.yml
services:
  mcp_server:
    build: ./mcp_app
    mem_limit: 512m
    cpus: 0.5
    pids_limit: 100
    read_only: true
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    cap_add:
      - NET_BIND_SERVICE
```

### Vulnerability Awareness

**Anthropic Testing Results:**
- **43% vulnerability rate** in AI-generated code
- Production deployments require additional security layers beyond sandbox

**Security Challenges:**
1. **Injection Risks:** Code injection, command injection
2. **Filesystem Misuse:** Unauthorized file access
3. **Compute Overuse:** Resource exhaustion attacks

**Mitigation Strategies:**

```python
# ✅ Input Validation
def search_product(query: str) -> dict:
    # Validate and sanitize input
    if not query or len(query) > 100:
        raise ValueError("Invalid query length")

    # Escape special characters
    sanitized_query = sanitize_input(query)

    return api_client.search(sanitized_query)

# ✅ Output Validation
def create_cart(products: list) -> dict:
    # Validate product structure
    for product in products:
        if not all(k in product for k in ["id", "quantity"]):
            raise ValueError("Invalid product structure")

    # Limit batch size
    if len(products) > 50:
        raise ValueError("Too many products in single request")

    return send_to_browser_server(products)
```

### Audit Logging

**Best Practice:** Log all MCP tool executions for security auditing.

```python
import logging
from datetime import datetime

logging.basicConfig(
    filename='mcp_audit.log',
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

@mcp.tool()
def search_product(query: str) -> dict:
    logging.info(f"Tool called: search_product | Query: {query}")

    try:
        results = api_client.search(query)
        logging.info(f"Results: {len(results)} products found")
        return results
    except Exception as e:
        logging.error(f"Error in search_product: {str(e)}")
        raise
```

## Tool Discovery and Management

### Using defer_loading for Large Tool Sets

**When to Use Tool Discovery:**
- ✅ Multiple MCP servers (200+ tools)
- ✅ Tool library growing over time
- ✅ Many specialized tools used infrequently

**When Traditional Tool Calling is Better:**
- ✅ Less than 10 tools total
- ✅ All tools frequently used
- ✅ Very small tool definitions (<100 tokens)

### Implementation Pattern

```python
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Mercadona")

# Core tools - loaded by default (non-deferred)
@mcp.tool()
def search_product(query: str) -> dict:
    """Search for products by name. Use this for general product searches."""
    return api_mercadona.search_product(query)

@mcp.tool()
def create_mercadona_cart(products: list) -> dict:
    """Add products to shopping cart. Most commonly used final step."""
    return browser.create_cart(products)

# Specialized tools - defer loading
@mcp.tool(defer_loading=True)
def get_products_by_subcategory(subcategory_id: int) -> list:
    """Get all products in a specific subcategory. Useful for browsing specific categories."""
    return api_mercadona.get_products_by_subcategory(subcategory_id)

@mcp.tool(defer_loading=True)
def get_types(subcategory_id: int) -> list:
    """Extract product type variations in a subcategory. Use for detailed filtering."""
    return api_mercadona.get_types(subcategory_id)
```

### Best Practices for Tool Discovery

**1. Keep 3-5 Most Frequently Used Tools Non-Deferred**

In our case:
- `search_product()` - Most common operation
- `create_mercadona_cart()` - Final step in most workflows
- `get_categories()` - Common starting point

**2. Write Clear, Descriptive Tool Names and Descriptions**

```python
# ✅ GOOD: Semantic keywords matching user intent
@mcp.tool()
def search_product(query: str) -> dict:
    """
    Search for products by name using Mercadona's search API.

    Use this when users ask to:
    - Find products by name
    - Search for ingredients
    - Look up specific items

    Examples: "tomatoes", "olive oil", "chicken breast"
    """
    pass

# ❌ BAD: Generic description
@mcp.tool()
def search_product(query: str) -> dict:
    """Searches products"""
    pass
```

**3. Organize Tools Logically**

```python
# Product Discovery Tools (defer most)
- search_product()           # Non-deferred (high frequency)
- get_categories()            # Non-deferred (high frequency)
- get_subcategories()         # Deferred
- get_products_by_subcategory() # Deferred
- get_types()                 # Deferred

# Product Analysis Tools (defer all)
- get_more_cheap_product()    # Deferred (specialized)
- compare_prices()            # Deferred (specialized)
- filter_by_nutrition()       # Deferred (specialized)

# Cart Management Tools (never defer)
- create_mercadona_cart()     # Non-deferred (always needed)
```

### Token Usage Improvements

**With Tool Discovery:**
- **85% reduction in token usage** while maintaining access to full tool library
- **Opus 4:** 49% → 74% success rate
- **Opus 4.5:** 79.5% → 88.1% success rate

## Privacy-Preserving Operations

### Tokenization Pattern

**Best Practice:** Keep sensitive data out of model context using tokenization.

```python
class PrivacyTokenizer:
    """Tokenize sensitive fields before sending to model"""

    def __init__(self):
        self.token_map = {}
        self.counter = 0

    def tokenize_user_data(self, user_data: dict) -> dict:
        """Replace sensitive fields with tokens"""
        tokenized = user_data.copy()

        # Tokenize email
        if "email" in user_data:
            token = f"EMAIL_TOKEN_{self.counter}"
            self.token_map[token] = user_data["email"]
            tokenized["email"] = token
            self.counter += 1

        # Tokenize phone
        if "phone" in user_data:
            token = f"PHONE_TOKEN_{self.counter}"
            self.token_map[token] = user_data["phone"]
            tokenized["phone"] = token
            self.counter += 1

        return tokenized

    def restore_tokens(self, data: dict) -> dict:
        """Restore real values when calling downstream tools"""
        restored = data.copy()

        for key, value in data.items():
            if isinstance(value, str) and value in self.token_map:
                restored[key] = self.token_map[value]

        return restored

# Usage example
tokenizer = PrivacyTokenizer()

@mcp.tool()
def create_order_with_privacy(user_email: str, products: list) -> dict:
    """Create order while preserving user privacy"""

    # Tokenize before processing in model context
    tokenized_data = tokenizer.tokenize_user_data({
        "email": user_email
    })

    # Model sees: {"email": "EMAIL_TOKEN_0"}
    # Process products...

    # Restore real values only when calling external API
    real_data = tokenizer.restore_tokens(tokenized_data)

    return external_api.create_order(real_data["email"], products)
```

### Data Minimization

**Best Practice:** Only return data that the model needs to see.

```python
@mcp.tool()
def get_user_preferences(user_id: str) -> dict:
    """Get user preferences without exposing PII"""

    full_user_data = database.get_user(user_id)
    # Full data contains: email, phone, address, payment_methods, etc.

    # Return only what's needed for recommendations
    return {
        "dietary_restrictions": full_user_data["dietary_restrictions"],
        "favorite_categories": full_user_data["favorite_categories"],
        "price_sensitivity": full_user_data["price_sensitivity"]
        # PII stays in execution environment
    }
```

## Architecture Patterns

### Current Architecture (Good Foundation)

```
┌─────────────────────────────────────────┐
│ Claude AI (User Interface)              │
│ - Natural language interaction           │
│ - MCP tool orchestration                │
└──────────────────┬──────────────────────┘
                   │ stdio
┌──────────────────▼──────────────────────┐
│ MCP Server (Docker - Sandboxed)         │
│ - FastMCP implementation                │
│ - 7 tools for product operations        │
│ - API client for Mercadona              │
└──────────────────┬──────────────────────┘
                   │ HTTP
        ┌──────────┴──────────┐
        ▼                     ▼
┌───────────────┐    ┌────────────────────┐
│ Mercadona API │    │ Browser Server     │
│ - Products    │    │ - Cart management  │
│ - Search      │    │ - Selenium         │
└───────────────┘    └────────────────────┘
```

### Recommended Enhancements

**1. Add Caching Layer**

```python
from functools import lru_cache
from datetime import datetime, timedelta

class CachedMercadolaAPI:
    """Cache API results to reduce token usage and latency"""

    def __init__(self, ttl_seconds=300):
        self.cache = {}
        self.ttl = ttl_seconds

    def get_categories(self):
        """Cache categories (rarely change)"""
        cache_key = "categories"

        if cache_key in self.cache:
            cached_data, timestamp = self.cache[cache_key]
            if datetime.now() - timestamp < timedelta(seconds=self.ttl):
                return cached_data

        # Fetch fresh data
        data = api_mercadona.get_categories()
        self.cache[cache_key] = (data, datetime.now())
        return data
```

**2. Implement Request Batching**

```python
@mcp.tool()
def batch_search_products(queries: list[str]) -> dict:
    """
    Search multiple products in one call to reduce round trips.
    More efficient than multiple individual searches.
    """
    results = {}

    for query in queries[:10]:  # Limit batch size
        results[query] = api_mercadona.search_product(query)

    # Return aggregated, filtered results
    return {
        "searches": len(results),
        "results": results
    }
```

**3. Add Error Recovery**

```python
from tenacity import retry, stop_after_attempt, wait_exponential

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10)
)
@mcp.tool()
def reliable_search_product(query: str) -> dict:
    """Search with automatic retry on failures"""
    try:
        return api_mercadona.search_product(query)
    except Exception as e:
        logging.error(f"Search failed for '{query}': {e}")
        raise
```

## Trade-offs and Considerations

### When to Use Code Execution with MCP

**✅ USE when:**
- You have 20+ tools across multiple MCP servers
- Tools generate large intermediate results
- Complex multi-step workflows are common
- Privacy/security requires data filtering
- Token costs are a concern

**❌ DON'T USE when:**
- Simple workflows with <10 tools
- All tool results are small and relevant
- Direct tool calls are sufficient
- Team lacks expertise in secure code execution

### Implementation Costs vs. Benefits

**Benefits:**
- 98.7% token reduction in complex workflows
- 60% faster execution
- Better privacy (data stays in execution environment)
- More scalable (handle 1000s of tools)

**Costs:**
- Infrastructure overhead (sandboxing, monitoring)
- Security complexity (43% vulnerability rate in AI code)
- Operational burden (logging, auditing)
- Development effort (validation, error handling)

### Decision Framework

```
Start with Traditional Tool Calls
         │
         ▼
   Are you hitting token limits?  ───NO───► Keep current approach
         │                                   Monitor token usage
        YES
         │
         ▼
   Do you have >20 tools?  ───NO───► Consider consolidating tools
         │                            Optimize tool descriptions
        YES
         │
         ▼
   Can you implement secure sandboxing?  ───NO───► Use Tool Discovery instead
         │                                          (defer_loading)
        YES
         │
         ▼
   Implement Code Execution with MCP
   + Sandboxing
   + Monitoring
   + Audit logging
```

## Implementation Checklist

### Security
- [ ] Docker container with resource limits
- [ ] Read-only filesystem where possible
- [ ] Security audit logging
- [ ] Input validation on all tools
- [ ] Output sanitization
- [ ] Network isolation
- [ ] Timeout controls

### Efficiency
- [ ] Tool discovery (defer_loading) for specialized tools
- [ ] Caching for frequently accessed data
- [ ] Minimal data returned from tools
- [ ] Batch operations where appropriate
- [ ] Progressive tool loading

### Privacy
- [ ] Tokenization for sensitive fields
- [ ] Data minimization in tool responses
- [ ] Secure token mapping
- [ ] PII stays in execution environment

### Monitoring
- [ ] Execution time tracking
- [ ] Token usage metrics
- [ ] Error rate monitoring
- [ ] Security event logging
- [ ] Resource usage monitoring

## References and Further Reading

**Anthropic Engineering Blog:**
- [Code execution with MCP: Building more efficient agents](https://www.anthropic.com/engineering/code-execution-with-mcp)
- [Advanced tool use](https://www.anthropic.com/engineering/advanced-tool-use)
- [Claude Code: Best practices for agentic coding](https://www.anthropic.com/engineering/claude-code-best-practices)

**Official Documentation:**
- [Tool Search Tool - Claude Docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)
- [Model Context Protocol (MCP) - Claude Docs](https://docs.anthropic.com/en/docs/agents-and-tools/mcp)
- [MCP GitHub Repository](https://github.com/modelcontextprotocol/servers)

**Key Metrics from Production:**
- 98.7% token reduction (150,000 → 2,000 tokens)
- 60% faster execution in multi-tool workflows
- 85% token reduction with Tool Discovery
- 43% vulnerability rate in AI-generated code (requires security measures)

## Contributing

When implementing these best practices:

1. **Start Small:** Implement one pattern at a time
2. **Measure Impact:** Track token usage before/after
3. **Security First:** Never compromise on sandboxing
4. **Document Changes:** Update this guide with learnings
5. **Test Thoroughly:** Especially security and error cases

---

**Last Updated:** 2025-12-06
**Based on:** Anthropic Engineering Blog (November 2025)
**Project:** Proyecto Mercadona MCP Implementation
