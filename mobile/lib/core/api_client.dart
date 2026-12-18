import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';

/// Compile-time endpoint. For a USB-connected physical device use
/// --dart-define=API_URL=http://127.0.0.1:8000 with adb reverse tcp:8000.
/// The production default is the existing hosted API; local builds must override it.
const apiBase = String.fromEnvironment(
  'API_URL',
  defaultValue: 'https://manage-api.intprosec.com',
);

class ApiException implements Exception {
  final int statusCode;
  final String message;
  const ApiException(this.statusCode, this.message);
  @override
  String toString() => message;
}

class ApiClient {
  ApiClient({this.token, String? baseUrl}) : _baseUrl = baseUrl ?? apiBase;
  String? token;
  final String _baseUrl;
  String get baseUrl => _baseUrl;

  Uri _uri(String path) => Uri.parse(
    '$_baseUrl${path.startsWith('/api/') ? path : '/api$path'}',
  );

  Map<String, String> get _headers => <String, String>{
    if (token != null) 'Authorization': 'Bearer $token',
  };

  /// Never turn an HTTP 401, 422 or 500 into a misleading connectivity error.
  /// Never include response bodies or credentials in connection diagnostics.
  static Never _connectionFailure(Object error) {
    if (error is TimeoutException) {
      throw const ApiException(0, 'PG server request timed out. Check the connection and retry.');
    }
    if (error is SocketException) {
      throw const ApiException(0, 'Cannot connect to Stay Sync. Check your internet connection and try again.');
    }
    if (error is HandshakeException || error is TlsException) {
      throw const ApiException(0, 'Could not establish a secure connection. Please try again.');
    }
    if (error is http.ClientException) {
      throw const ApiException(0, 'Network request failed. Check your connection and try again.');
    }
    throw error;
  }

  static dynamic _decode(http.Response response) {
    try {
      return jsonDecode(utf8.decode(response.bodyBytes));
    } on FormatException {
      if (response.statusCode >= 400) {
        throw ApiException(response.statusCode,
            'The server is temporarily unavailable. Please try again.');
      }
      throw const ApiException(0, 'Unable to read the server response. Please try again.');
    }
  }

  // Map structured Pydantic errors to user-facing instructions.
  static String _validationMessage(dynamic detail) {
    if (detail is! List || detail.isEmpty) {
      return 'Please review the information and try again.';
    }
    final messages = <String>[];
    for (final issue in detail) {
      if (issue is! Map) continue;
      final location = issue['loc'];
      final key = location is List && location.isNotEmpty
          ? location.last.toString()
          : 'field';
      final field = key.replaceAll('_', ' ');
      final label = field.isNotEmpty
          ? '${field[0].toUpperCase()}${field.substring(1)}'
          : 'Field';
      final type = '${issue['type'] ?? ''}';
      final ctx = issue['ctx'];
      if (type == 'missing') {
        messages.add('$label is required.');
      } else if (type == 'string_too_short') {
        final minimum = ctx is Map ? ctx['min_length'] : null;
        messages.add(minimum is num
            ? '$label must contain at least $minimum characters.'
            : 'Please enter a longer $field.');
      } else if (type == 'string_too_long') {
        messages.add('$label is too long.');
      } else if (type == 'greater_than' || type == 'greater_than_equal') {
        messages.add('Please enter a larger value for $field.');
      } else if (type == 'less_than' || type == 'less_than_equal') {
        messages.add('Please enter a smaller value for $field.');
      } else {
        messages.add('Please check $field.');
      }
      if (messages.length >= 3) break;
    }
    return messages.isEmpty
        ? 'Please review the information and try again.'
        : messages.join(' ');
  }

  static void _requireSuccess(http.Response response, dynamic decoded) {
    if (response.statusCode < 400) return;
    final detail = decoded is Map ? decoded['detail'] : null;
    if (response.statusCode == 422 && detail is! String) {
      throw ApiException(422, _validationMessage(detail));
    }
    throw ApiException(response.statusCode,
        detail is String && detail.isNotEmpty
            ? detail
            : 'Unable to complete the request. Please try again.');
  }

  Future<Uint8List> download(String path) async {
    try {
      final response = await http
          .get(_uri(path), headers: _headers)
          .timeout(const Duration(seconds: 30));
      if (response.statusCode >= 400) {
        throw ApiException(response.statusCode,
            'Attachment unavailable or access denied (HTTP ${response.statusCode}).');
      }
      return response.bodyBytes;
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error) {
      _connectionFailure(error);
    } on SocketException catch (error) {
      _connectionFailure(error);
    } on HandshakeException catch (error) {
      _connectionFailure(error);
    } on http.ClientException catch (error) {
      _connectionFailure(error);
    }
  }

  Future<dynamic> upload(String path, String filename, List<int> bytes,
      String mime) async {
    if (bytes.length > 10 * 1024 * 1024) {
      throw const ApiException(413, 'Maximum attachment size is 10 MB');
    }
    final request = http.MultipartRequest('POST', _uri(path));
    request.headers.addAll(_headers);
    request.files.add(http.MultipartFile.fromBytes(
      'file', bytes, filename: filename, contentType: _mediaType(mime),
    ));
    try {
      final response = await http.Response.fromStream(
        await request.send().timeout(const Duration(seconds: 45)),
      );
      final parsed = _decode(response);
      _requireSuccess(response, parsed);
      return parsed;
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error) {
      _connectionFailure(error);
    } on SocketException catch (error) {
      _connectionFailure(error);
    } on HandshakeException catch (error) {
      _connectionFailure(error);
    } on http.ClientException catch (error) {
      _connectionFailure(error);
    }
  }

  static MediaType _mediaType(String mime) {
    final parts = mime.split('/');
    return MediaType(parts.first,
        parts.length > 1 ? parts[1] : 'octet-stream');
  }

  Future<dynamic> request(String path,
      {String method = 'GET', Map<String, dynamic>? body}) async {
    final req = http.Request(method, _uri(path));
    req.headers.addAll(_headers);
    req.headers['Content-Type'] = 'application/json';
    if (body != null) req.body = jsonEncode(body);
    try {
      final response = await http.Response.fromStream(
        await req.send().timeout(const Duration(seconds: 90)),
      );
      final parsed = _decode(response);
      _requireSuccess(response, parsed);
      return parsed;
    } on ApiException {
      rethrow;
    } on TimeoutException catch (error) {
      _connectionFailure(error);
    } on SocketException catch (error) {
      _connectionFailure(error);
    } on HandshakeException catch (error) {
      _connectionFailure(error);
    } on http.ClientException catch (error) {
      _connectionFailure(error);
    }
  }
}

typedef AttachmentUpload = Future<dynamic> Function(
    String, String, List<int>, String);
typedef ApiRequest = Future<dynamic> Function(String,
    {String method, Map<String, dynamic>? body});
