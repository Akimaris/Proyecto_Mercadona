"""
Enhanced MCP Server Example with Best Practices

This file demonstrates best practices from Anthropic's "Code execution with MCP" guidance:
- Tool discovery with defer_loading
- Input validation and sanitization
- Audit logging
- Rate limiting
- Output filtering for token efficiency
- Security considerations

This is an EXAMPLE file showing recommended patterns. The original mcp_server_mercadona.py
is functional and this file serves as a reference for future enhancements.
"""

from mcp.server.fastmcp import FastMCP
from api_mercadona import get_categories as api_get_categories
from api_mercadona import search_products as api_search_product
from api_mercadona import get_subcategories as api_get_subcategories
from api_mercadona import get_products_by_subcategory as api_get_products_by_subcategory
from api_mercadona import get_types as api_get_types
from utils_products import get_more_cheap_product as utils_get_more_cheap_product

import json
import requests
import logging
import re
from typing import Any
from datetime import datetime
from functools import wraps
from collections import defaultdict

# ============================================================================
# CONFIGURATION & INITIALIZATION
# ============================================================================

mcp = FastMCP("mercadona")

# Configure logging for security audit
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/app/logs/mcp_audit.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("mcp_mercadona")

# Global state
search_api_key = None

# ============================================================================
# SECURITY UTILITIES
# ============================================================================

class InputValidator:
    """
    Centralized input validation following security best practices.
    Prevents injection attacks and validates data types.
    """

    @staticmethod
    def validate_string(
        value: Any,
        field_name: str,
        min_length: int = 1,
        max_length: int = 100,
        pattern: str = None
    ) -> str:
        """Validate string input with optional regex pattern"""

        if not isinstance(value, str):
            raise ValueError(f"{field_name} must be a string, got {type(value).__name__}")

        if len(value) < min_length:
            raise ValueError(f"{field_name} too short (min {min_length} chars)")

        if len(value) > max_length:
            raise ValueError(f"{field_name} too long (max {max_length} chars)")

        if pattern and not re.match(pattern, value):
            raise ValueError(f"{field_name} contains invalid characters")

        return value

    @staticmethod
    def validate_integer(
        value: Any,
        field_name: str,
        min_value: int = None,
        max_value: int = None
    ) -> int:
        """Validate integer input with bounds checking"""

        # Try to convert string to int if needed
        if isinstance(value, str):
            try:
                value = int(value)
            except ValueError:
                raise ValueError(f"{field_name} must be a valid integer")

        if not isinstance(value, int):
            raise ValueError(f"{field_name} must be an integer")

        if min_value is not None and value < min_value:
            raise ValueError(f"{field_name} must be >= {min_value}")

        if max_value is not None and value > max_value:
            raise ValueError(f"{field_name} must be <= {max_value}")

        return value

    @staticmethod
    def validate_product_list(products: Any) -> list:
        """Validate list of product IDs"""

        if not isinstance(products, list):
            raise ValueError("products must be a list")

        if len(products) == 0:
            raise ValueError("products list cannot be empty")

        if len(products) > 50:
            raise ValueError("products list too large (max 50 items)")

        # Validate each product ID
        validated = []
        for i, product_id in enumerate(products):
            try:
                validated_id = InputValidator.validate_integer(
                    product_id,
                    f"products[{i}]",
                    min_value=1
                )
                validated.append(validated_id)
            except ValueError as e:
                raise ValueError(f"Invalid product at index {i}: {e}")

        return validated


class RateLimiter:
    """
    Simple rate limiter to prevent abuse.
    Implements sliding window rate limiting per tool.
    """

    def __init__(self, max_calls: int = 100, window_seconds: int = 60):
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self.calls = defaultdict(list)

    def check_limit(self, tool_name: str) -> None:
        """Check if rate limit would be exceeded"""
        now = datetime.now()
        window_start = now.timestamp() - self.window_seconds

        # Remove old calls outside the window
        self.calls[tool_name] = [
            call_time for call_time in self.calls[tool_name]
            if call_time > window_start
        ]

        # Check if limit exceeded
        if len(self.calls[tool_name]) >= self.max_calls:
            raise RuntimeError(
                f"Rate limit exceeded for {tool_name}: "
                f"{self.max_calls} calls per {self.window_seconds}s"
            )

        # Record this call
        self.calls[tool_name].append(now.timestamp())

    def get_remaining_calls(self, tool_name: str) -> int:
        """Get remaining calls in current window"""
        now = datetime.now()
        window_start = now.timestamp() - self.window_seconds

        # Count recent calls
        recent_calls = [
            call_time for call_time in self.calls[tool_name]
            if call_time > window_start
        ]

        return max(0, self.max_calls - len(recent_calls))


# Global instances
validator = InputValidator()
rate_limiter = RateLimiter(max_calls=100, window_seconds=60)


def audit_log(func):
    """
    Decorator for automatic audit logging of all tool calls.
    Logs execution time, parameters, results, and errors.
    """
    @wraps(func)
    def wrapper(*args, **kwargs):
        import time

        start_time = time.time()
        tool_name = func.__name__

        # Log call
        logger.info(f"Tool called: {tool_name} | Params: {kwargs}")

        try:
            # Check rate limit
            rate_limiter.check_limit(tool_name)

            # Execute tool
            result = func(*args, **kwargs)

            # Log success
            execution_time = time.time() - start_time
            logger.info(
                f"Tool completed: {tool_name} | "
                f"Time: {execution_time:.3f}s | "
                f"Status: success"
            )

            return result

        except Exception as e:
            # Log error
            execution_time = time.time() - start_time
            logger.error(
                f"Tool failed: {tool_name} | "
                f"Time: {execution_time:.3f}s | "
                f"Error: {str(e)}",
                exc_info=True
            )
            raise

    return wrapper


# ============================================================================
# CORE TOOLS - HIGH FREQUENCY (Non-deferred)
# ============================================================================
# These tools are loaded immediately as they're used in most workflows

@mcp.tool()
@audit_log
def get_categories():
    """
    Fetches all product categories from Mercadona.

    Use this when users want to:
    - Browse available categories
    - Start a new shopping workflow
    - Explore product organization

    Returns:
        str: Formatted list of categories with IDs

    Best Practice: This is a frequently used starting point, so it's NOT deferred.
    """

    categories_dict = api_get_categories()

    # Token efficiency: Return concise format
    categories = "Categories:\n"
    for category_id, category_values in categories_dict.items():
        categories += f"- {category_values['name']} (ID: {category_id})\n"

    return categories


@mcp.tool()
@audit_log
def search_product(query: str):
    """
    Search for products by name using Mercadona's search API.

    Use this for:
    - Finding products by name
    - Searching for ingredients
    - Looking up specific items

    Examples: "tomatoes", "olive oil", "chicken breast"

    Args:
        query (str): Product search query (2-100 characters)

    Returns:
        str: Top 10 matching products with names, IDs, and prices

    Best Practice: High-frequency tool, NOT deferred. Includes validation.
    """

    # Input validation - prevents injection attacks
    query = validator.validate_string(
        query,
        "query",
        min_length=2,
        max_length=100,
        pattern=r'^[a-zA-Z0-9\s\-áéíóúñÁÉÍÓÚÑüÜ]+$'
    )

    results = api_search_product(query, search_api_key)

    if not results:
        return "No products found."

    # Token efficiency: Limit results to top 10
    response = f"Search results for '{query}':\n"
    for i, (product_id, product) in enumerate(results.items()):
        if i >= 10:  # Limit to reduce token usage
            response += f"... and {len(results) - 10} more products\n"
            break
        response += f"- {product['name']} (ID: {product_id}, €{product['price']})\n"

    return response


@mcp.tool()
@audit_log
def create_mercadona_cart(products: list[int]):
    """
    Create a shopping cart with the specified products.

    This is the final step in most workflows - always needed, never deferred.

    Args:
        products (list[int]): Product IDs to add (1-50 items)

    Returns:
        str: Success or error message

    Best Practice: Critical final step, NOT deferred. Validates product list.
    """

    # Validate product list
    products = validator.validate_product_list(products)

    # Send to browser server
    try:
        response = requests.post(
            'http://host.docker.internal:8080/create_cart',
            json={'products': products},
            timeout=10  # Prevent hanging
        )

        if response.status_code != 200:
            logger.error(f"Cart creation failed: {response.status_code} - {response.text}")
            return f"Failed to create cart: {response.status_code}"

        logger.info(f"Cart created successfully with {len(products)} products")
        return f"Cart created successfully with {len(products)} products."

    except requests.exceptions.Timeout:
        logger.error("Cart creation timed out")
        return "Cart creation timed out. Please try again."
    except requests.exceptions.ConnectionError:
        logger.error("Cannot connect to browser server")
        return "Cannot connect to browser server. Is it running?"


# ============================================================================
# SPECIALIZED TOOLS - LOWER FREQUENCY
# ============================================================================
# Note: FastMCP doesn't support defer_loading parameter in current version,
# but this shows the pattern for when it's available or for custom implementations

@mcp.tool()  # In future: @mcp.tool(defer_loading=True)
@audit_log
def get_subcategories(category_id: str):
    """
    Get subcategories for a specific category.

    Use for detailed category browsing when users want to narrow down
    their product search.

    Args:
        category_id (str): Category ID from get_categories()

    Returns:
        str: List of subcategories with IDs

    Best Practice: Specialized tool, would benefit from defer_loading.
    """

    # Validate category ID
    category_id = validator.validate_integer(
        category_id,
        "category_id",
        min_value=1
    )

    subcategories_dict = api_get_subcategories(str(category_id))

    if not subcategories_dict:
        return f"No subcategories found for category {category_id}."

    subcategories = f"Subcategories for category {category_id}:\n"
    for subcategory_id, subcategory in subcategories_dict.items():
        subcategories += f"- {subcategory['name']} (ID: {subcategory_id})\n"

    return subcategories


@mcp.tool()  # In future: @mcp.tool(defer_loading=True)
@audit_log
def get_products_by_subcategory(subcategory_id: str):
    """
    Get all products in a specific subcategory.

    Useful for browsing specific product categories in detail.

    Args:
        subcategory_id (str): Subcategory ID from get_subcategories()

    Returns:
        str: List of products with IDs and prices (max 20 shown)

    Best Practice: Specialized browsing tool, ideal for defer_loading.
    Token efficient - limits output to 20 products.
    """

    # Validate subcategory ID
    subcategory_id = validator.validate_integer(
        subcategory_id,
        "subcategory_id",
        min_value=1
    )

    products = api_get_products_by_subcategory(str(subcategory_id))

    if not products:
        return f"No products found in subcategory {subcategory_id}."

    # Token efficiency: Limit to 20 products
    response = f"Products in subcategory {subcategory_id}:\n"
    for i, (product_id, product) in enumerate(products.items()):
        if i >= 20:
            response += f"... and {len(products) - 20} more products\n"
            break
        response += f"- {product['name']} (ID: {product_id}, €{product['price']})\n"

    return response


@mcp.tool()  # In future: @mcp.tool(defer_loading=True)
@audit_log
def get_types(subcategory_id: str):
    """
    Extract product type variations within a subcategory.

    Use for detailed filtering when users want specific product variants
    (e.g., "organic", "whole grain", "low-fat").

    Args:
        subcategory_id (str): Subcategory ID

    Returns:
        str: List of product types/variations

    Best Practice: Very specialized tool, excellent candidate for defer_loading.
    """

    # Validate subcategory ID
    subcategory_id = validator.validate_integer(
        subcategory_id,
        "subcategory_id",
        min_value=1
    )

    types = api_get_types(int(subcategory_id))

    if not types:
        return f"No product types found for subcategory {subcategory_id}."

    response = "Product types:\n"
    for type_name in types:
        response += f"- {type_name}\n"

    return response


@mcp.tool()  # In future: @mcp.tool(defer_loading=True)
@audit_log
def get_more_cheap_product(subcategory_id: str, type: str = ""):
    """
    Find the cheapest product in a subcategory, optionally filtered by type.

    Use when users are budget-conscious and want the most affordable option.

    Args:
        subcategory_id (str): Subcategory ID to search
        type (str): Optional product type filter

    Returns:
        str: Cheapest product ID and price

    Best Practice: Specialized price comparison tool, good for defer_loading.
    """

    # Validate inputs
    subcategory_id = validator.validate_integer(
        subcategory_id,
        "subcategory_id",
        min_value=1
    )

    if type:
        type = validator.validate_string(
            type,
            "type",
            min_length=1,
            max_length=50
        )

    products = api_get_products_by_subcategory(str(subcategory_id))
    product_id, price = utils_get_more_cheap_product(products, type)

    if product_id is None:
        return f"No products found in subcategory {subcategory_id} with type '{type}'."

    return f"Cheapest product: ID {product_id}, €{price}"


# ============================================================================
# ADVANCED PATTERN: BATCH OPERATIONS
# ============================================================================
# Demonstrates how to reduce round trips by batching operations

@mcp.tool()
@audit_log
def batch_search_products(queries: list[str]):
    """
    Search for multiple products in a single call.

    More efficient than multiple individual search_product() calls.
    Reduces token usage and latency.

    Args:
        queries (list[str]): List of search queries (max 5)

    Returns:
        str: Aggregated search results for all queries

    Best Practice: Batch operations reduce token usage and API calls.
    """

    if not isinstance(queries, list):
        raise ValueError("queries must be a list")

    if len(queries) == 0:
        raise ValueError("queries list cannot be empty")

    if len(queries) > 5:
        raise ValueError("Maximum 5 queries per batch")

    # Validate each query
    validated_queries = []
    for i, query in enumerate(queries):
        try:
            validated = validator.validate_string(
                query,
                f"queries[{i}]",
                min_length=2,
                max_length=100
            )
            validated_queries.append(validated)
        except ValueError as e:
            raise ValueError(f"Invalid query at index {i}: {e}")

    # Perform batch search
    all_results = {}
    for query in validated_queries:
        results = api_search_product(query, search_api_key)
        all_results[query] = results if results else {}

    # Format response concisely
    response = f"Batch search results ({len(validated_queries)} queries):\n\n"

    for query, results in all_results.items():
        response += f"'{query}': "
        if not results:
            response += "No products found\n"
        else:
            # Show top 3 per query
            top_3 = list(results.items())[:3]
            response += f"{len(results)} products found\n"
            for product_id, product in top_3:
                response += f"  - {product['name']} (€{product['price']})\n"

    return response


# ============================================================================
# MAIN ENTRY POINT
# ============================================================================

if __name__ == "__main__":
    # Load API key from secrets
    try:
        with open('../secrets.json', 'r') as file:
            secrets = json.load(file)
            search_api_key = secrets.get('search_key')

            if not search_api_key:
                raise ValueError("search_key not found in secrets.json")

        logger.info("MCP server starting with enhanced security features")
        logger.info("Rate limiting: 100 calls per 60s per tool")
        logger.info("Audit logging enabled")

        # Run MCP server
        mcp.run(transport='stdio')

    except FileNotFoundError:
        logger.error("secrets.json not found. Please create from secrets_template.json")
        raise
    except Exception as e:
        logger.error(f"Failed to start MCP server: {e}")
        raise
