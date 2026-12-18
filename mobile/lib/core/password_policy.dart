String? passwordIssue(String value) {
  if (value.length < 8 || value.length > 128 ||
      !RegExp(r'[A-Z]').hasMatch(value) || !RegExp(r'[a-z]').hasMatch(value) ||
      !RegExp(r'[0-9]').hasMatch(value) || !RegExp(r'[^a-zA-Z0-9\s]').hasMatch(value) ||
      {'password1!', 'password123!', 'qwerty123!', 'admin123!', 'welcome1!'}.contains(value.toLowerCase())) {
    return 'Use 8–128 characters: uppercase, lowercase, number and symbol. Avoid common passwords.';
  }
  return null;
}
