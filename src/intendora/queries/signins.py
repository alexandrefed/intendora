"""Statements of the sign-ins of AIs: when each registered client last exchanged an authorization code (a real sign-in, never a refresh)."""

RECORD_SIGN_IN = "MERGE (s:OAuthSignIn {client_id: $client_id}) SET s.at = $at RETURN count(s) AS n"
GET_SIGN_IN = "MATCH (s:OAuthSignIn {client_id: $client_id}) RETURN s.at AS at"
