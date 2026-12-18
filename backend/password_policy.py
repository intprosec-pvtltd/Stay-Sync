"""Shared new-password policy; never applied to existing password login."""
import re
from fastapi import HTTPException

def strong_password(value):
    return (8 <= len(value) <= 128 and bool(re.search(r'[A-Z]', value))
            and bool(re.search(r'[a-z]', value)) and bool(re.search(r'[0-9]', value))
            and any(not c.isalnum() and not c.isspace() for c in value)
            and value.casefold() not in {'password1!', 'password123!', 'qwerty123!', 'admin123!', 'welcome1!'})

def require_strong(value):
    if not strong_password(value):
        raise HTTPException(422, 'Use 8–128 characters with uppercase, lowercase, a number and a symbol. Avoid common passwords.')
    return value
