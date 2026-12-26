/// Take the first active property, using the same stable ordering as the API.
/// Property zero is the valid primary PG; -1 means no selection.
List<Map<String, dynamic>> activeCreationProperties(
  Iterable<Map<String, dynamic>> properties,
) {
  return properties.where((p) =>
      p['archived'] != true && p['deleted'] != true &&
      p['id'] is int && (p['id'] as int) >= 0).toList();
}

int? firstCreationProperty(Iterable<Map<String, dynamic>> properties) {
  final active = activeCreationProperties(properties);
  return active.isEmpty ? null : active.first['id'] as int;
}
