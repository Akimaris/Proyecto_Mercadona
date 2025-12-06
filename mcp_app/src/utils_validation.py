"""
Input Validation Utilities for MCP Server

This module provides reusable validation functions following security best practices
from Anthropic's MCP guidance. Use these to prevent injection attacks and validate
all user inputs.

Usage:
    from utils_validation import InputValidator

    validator = InputValidator()
    safe_query = validator.validate_string(user_input, "query", max_length=100)
"""

import re
from typing import Any, Optional


class InputValidator:
    """
    Centralized input validation for MCP tools.

    Prevents common vulnerabilities:
    - Injection attacks (SQL, command, code injection)
    - Buffer overflows
    - Type confusion
    - DoS via large inputs
    """

    # Common validation patterns
    PATTERNS = {
        'alphanumeric': r'^[a-zA-Z0-9]+$',
        'alphanumeric_spaces': r'^[a-zA-Z0-9\s]+$',
        'alphanumeric_extended': r'^[a-zA-Z0-9\s\-áéíóúñÁÉÍÓÚÑüÜ]+$',
        'numeric': r'^\d+$',
        'email': r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$',
    }

    @staticmethod
    def validate_string(
        value: Any,
        field_name: str,
        min_length: int = 1,
        max_length: int = 100,
        pattern: Optional[str] = None,
        allow_empty: bool = False
    ) -> str:
        """
        Validate string input with length and pattern constraints.

        Args:
            value: Input value to validate
            field_name: Name of field (for error messages)
            min_length: Minimum allowed length
            max_length: Maximum allowed length
            pattern: Optional regex pattern for validation
            allow_empty: Whether to allow empty strings

        Returns:
            str: Validated string

        Raises:
            ValueError: If validation fails

        Example:
            >>> validator = InputValidator()
            >>> query = validator.validate_string(
            ...     user_input,
            ...     "search_query",
            ...     min_length=2,
            ...     max_length=100,
            ...     pattern=InputValidator.PATTERNS['alphanumeric_extended']
            ... )
        """

        # Type check
        if not isinstance(value, str):
            raise ValueError(
                f"{field_name} must be a string, got {type(value).__name__}"
            )

        # Empty check
        if not value and not allow_empty:
            raise ValueError(f"{field_name} cannot be empty")

        if not value and allow_empty:
            return value

        # Length validation
        if len(value) < min_length:
            raise ValueError(
                f"{field_name} too short: {len(value)} chars "
                f"(minimum {min_length})"
            )

        if len(value) > max_length:
            raise ValueError(
                f"{field_name} too long: {len(value)} chars "
                f"(maximum {max_length})"
            )

        # Pattern validation
        if pattern and not re.match(pattern, value):
            raise ValueError(
                f"{field_name} contains invalid characters. "
                f"Expected pattern: {pattern}"
            )

        return value

    @staticmethod
    def validate_integer(
        value: Any,
        field_name: str,
        min_value: Optional[int] = None,
        max_value: Optional[int] = None,
        convert_string: bool = True
    ) -> int:
        """
        Validate integer input with bounds checking.

        Args:
            value: Input value to validate
            field_name: Name of field (for error messages)
            min_value: Minimum allowed value (inclusive)
            max_value: Maximum allowed value (inclusive)
            convert_string: Whether to convert string to int

        Returns:
            int: Validated integer

        Raises:
            ValueError: If validation fails

        Example:
            >>> validator = InputValidator()
            >>> category_id = validator.validate_integer(
            ...     user_input,
            ...     "category_id",
            ...     min_value=1,
            ...     max_value=999999
            ... )
        """

        # Try to convert string to int if allowed
        if convert_string and isinstance(value, str):
            try:
                value = int(value)
            except ValueError:
                raise ValueError(
                    f"{field_name} must be a valid integer, got '{value}'"
                )

        # Type check
        if not isinstance(value, int):
            raise ValueError(
                f"{field_name} must be an integer, got {type(value).__name__}"
            )

        # Range validation
        if min_value is not None and value < min_value:
            raise ValueError(
                f"{field_name} too small: {value} "
                f"(minimum {min_value})"
            )

        if max_value is not None and value > max_value:
            raise ValueError(
                f"{field_name} too large: {value} "
                f"(maximum {max_value})"
            )

        return value

    @staticmethod
    def validate_float(
        value: Any,
        field_name: str,
        min_value: Optional[float] = None,
        max_value: Optional[float] = None,
        convert_string: bool = True
    ) -> float:
        """
        Validate float input with bounds checking.

        Args:
            value: Input value to validate
            field_name: Name of field (for error messages)
            min_value: Minimum allowed value (inclusive)
            max_value: Maximum allowed value (inclusive)
            convert_string: Whether to convert string to float

        Returns:
            float: Validated float

        Raises:
            ValueError: If validation fails
        """

        # Try to convert string to float if allowed
        if convert_string and isinstance(value, str):
            try:
                value = float(value)
            except ValueError:
                raise ValueError(
                    f"{field_name} must be a valid number, got '{value}'"
                )

        # Type check
        if not isinstance(value, (int, float)):
            raise ValueError(
                f"{field_name} must be a number, got {type(value).__name__}"
            )

        # Range validation
        if min_value is not None and value < min_value:
            raise ValueError(
                f"{field_name} too small: {value} "
                f"(minimum {min_value})"
            )

        if max_value is not None and value > max_value:
            raise ValueError(
                f"{field_name} too large: {value} "
                f"(maximum {max_value})"
            )

        return float(value)

    @staticmethod
    def validate_list(
        value: Any,
        field_name: str,
        min_items: int = 0,
        max_items: int = 100,
        item_type: Optional[type] = None,
        allow_empty: bool = True
    ) -> list:
        """
        Validate list input with size and type constraints.

        Args:
            value: Input value to validate
            field_name: Name of field (for error messages)
            min_items: Minimum number of items
            max_items: Maximum number of items
            item_type: Expected type of list items (optional)
            allow_empty: Whether to allow empty lists

        Returns:
            list: Validated list

        Raises:
            ValueError: If validation fails

        Example:
            >>> validator = InputValidator()
            >>> product_ids = validator.validate_list(
            ...     user_input,
            ...     "product_ids",
            ...     min_items=1,
            ...     max_items=50,
            ...     item_type=int
            ... )
        """

        # Type check
        if not isinstance(value, list):
            raise ValueError(
                f"{field_name} must be a list, got {type(value).__name__}"
            )

        # Empty check
        if not value and not allow_empty:
            raise ValueError(f"{field_name} cannot be empty")

        # Size validation
        if len(value) < min_items:
            raise ValueError(
                f"{field_name} has too few items: {len(value)} "
                f"(minimum {min_items})"
            )

        if len(value) > max_items:
            raise ValueError(
                f"{field_name} has too many items: {len(value)} "
                f"(maximum {max_items})"
            )

        # Item type validation
        if item_type:
            for i, item in enumerate(value):
                if not isinstance(item, item_type):
                    raise ValueError(
                        f"{field_name}[{i}] must be {item_type.__name__}, "
                        f"got {type(item).__name__}"
                    )

        return value

    @staticmethod
    def validate_dict(
        value: Any,
        field_name: str,
        required_keys: Optional[list] = None,
        optional_keys: Optional[list] = None
    ) -> dict:
        """
        Validate dictionary input with key requirements.

        Args:
            value: Input value to validate
            field_name: Name of field (for error messages)
            required_keys: Keys that must be present
            optional_keys: Keys that are optional (if None, any keys allowed)

        Returns:
            dict: Validated dictionary

        Raises:
            ValueError: If validation fails

        Example:
            >>> validator = InputValidator()
            >>> config = validator.validate_dict(
            ...     user_input,
            ...     "config",
            ...     required_keys=["name", "price"],
            ...     optional_keys=["description"]
            ... )
        """

        # Type check
        if not isinstance(value, dict):
            raise ValueError(
                f"{field_name} must be a dictionary, got {type(value).__name__}"
            )

        # Required keys check
        if required_keys:
            missing_keys = set(required_keys) - set(value.keys())
            if missing_keys:
                raise ValueError(
                    f"{field_name} missing required keys: {missing_keys}"
                )

        # Optional keys check
        if optional_keys is not None:
            allowed_keys = set(required_keys or []) | set(optional_keys)
            extra_keys = set(value.keys()) - allowed_keys
            if extra_keys:
                raise ValueError(
                    f"{field_name} has unexpected keys: {extra_keys}"
                )

        return value

    @staticmethod
    def sanitize_string(value: str, allowed_chars: Optional[str] = None) -> str:
        """
        Remove potentially dangerous characters from string.

        Args:
            value: String to sanitize
            allowed_chars: String of allowed characters (if None, uses default)

        Returns:
            str: Sanitized string

        Example:
            >>> validator = InputValidator()
            >>> safe_query = validator.sanitize_string(
            ...     user_input,
            ...     allowed_chars="abcdefghijklmnopqrstuvwxyz0123456789 "
            ... )
        """

        if allowed_chars is None:
            # Default: alphanumeric + common safe characters
            allowed_chars = (
                "abcdefghijklmnopqrstuvwxyz"
                "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                "0123456789"
                " -_"
                "áéíóúñÁÉÍÓÚÑüÜ"  # Spanish characters
            )

        allowed_set = set(allowed_chars)
        sanitized = ''.join(c for c in value if c in allowed_set)

        return sanitized


class ProductValidator:
    """
    Specialized validators for Mercadona product data.
    """

    @staticmethod
    def validate_product_id(product_id: Any) -> int:
        """Validate a single product ID"""
        validator = InputValidator()
        return validator.validate_integer(
            product_id,
            "product_id",
            min_value=1,
            max_value=999999999
        )

    @staticmethod
    def validate_product_list(products: Any, max_items: int = 50) -> list[int]:
        """
        Validate a list of product IDs.

        Args:
            products: List of product IDs to validate
            max_items: Maximum number of products allowed

        Returns:
            list[int]: Validated list of product IDs

        Raises:
            ValueError: If validation fails
        """
        validator = InputValidator()

        # Validate list structure
        products = validator.validate_list(
            products,
            "products",
            min_items=1,
            max_items=max_items,
            allow_empty=False
        )

        # Validate each product ID
        validated_products = []
        for i, product_id in enumerate(products):
            try:
                validated_id = ProductValidator.validate_product_id(product_id)
                validated_products.append(validated_id)
            except ValueError as e:
                raise ValueError(f"Invalid product at index {i}: {e}")

        return validated_products

    @staticmethod
    def validate_category_id(category_id: Any) -> int:
        """Validate a category ID"""
        validator = InputValidator()
        return validator.validate_integer(
            category_id,
            "category_id",
            min_value=1,
            max_value=999
        )

    @staticmethod
    def validate_subcategory_id(subcategory_id: Any) -> int:
        """Validate a subcategory ID"""
        validator = InputValidator()
        return validator.validate_integer(
            subcategory_id,
            "subcategory_id",
            min_value=1,
            max_value=999999
        )

    @staticmethod
    def validate_search_query(query: Any) -> str:
        """
        Validate a product search query.

        Args:
            query: Search query string

        Returns:
            str: Validated and sanitized query

        Raises:
            ValueError: If validation fails
        """
        validator = InputValidator()

        # Validate string structure
        query = validator.validate_string(
            query,
            "search_query",
            min_length=2,
            max_length=100,
            pattern=validator.PATTERNS['alphanumeric_extended']
        )

        # Additional sanitization
        query = validator.sanitize_string(query)

        if not query:
            raise ValueError("Query contains no valid characters after sanitization")

        return query
