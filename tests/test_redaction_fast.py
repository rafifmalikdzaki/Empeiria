"""Redaction fast paths must exactly preserve the full matching rules."""

import hashlib
import unittest
from collections import Counter
from contextlib import ExitStack
from itertools import product
from unittest.mock import patch

from faultbook import redact


def original(value, truncate=True):
    value = redact._PEM.sub(redact.MASK, value)
    value = redact._URL.sub(r"\1" + redact.MASK + "@", value)
    value = redact._HEADER.sub(r"\1" + redact.MASK, value)
    value = redact._AUTH.sub(r"\1 " + redact.MASK, value)
    value = redact._ASSIGNMENT.sub(r"\g<prefix>" + redact.MASK, value)
    value = redact._TOKEN.sub(redact.MASK, value)
    if truncate and len(value) > redact.LIMIT:
        digest = hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()
        value = value[: redact.LIMIT] + f"...[cut, sha256={digest}]"
    return value


class FastPaths(unittest.TestCase):
    def test_ids_and_inert_messages_do_not_run_substitution_engines(self):
        calls = Counter()

        class Spy:
            def __init__(self, key, regex):
                self.key = key
                self.regex = regex

            def sub(self, *args):
                calls[self.key] += 1
                return self.regex.sub(*args)

        with ExitStack() as stack:
            for k in ("_PEM", "_URL", "_HEADER", "_AUTH", "_ASSIGNMENT", "_TOKEN"):
                stack.enter_context(patch.object(redact, k, Spy(k, getattr(redact, k))))
            for value in (
                "event_id",
                "e-0902d56ff192a150fe4a",
                "s-01234" * 4,
                "Read table 0002-0003 from local fixtures.",
                "unknown",
            ):
                self.assertEqual(redact.text(value), value)
        self.assertEqual(calls, Counter())

    def test_equivalence_with_case_spacing_mixed_languages_and_masking(self):
        names = (
            "api-key",
            "APIKEY",
            "private_key",
            "cookie",
            "Token",
            "SECRET",
            "passphrase",
            "PASSWD",
            "passworD",
            "service_API",
            "access_key",
            "authorization",
            "SECRET_K",
            "Seſsion_toKen",
            "authorİzation",
        )
        for key, prefix, suffix in product(
            names,
            ("", "--", "-", "prefix_", "κ"),
            (
                "=abc",
                ": xyz",
                '\\" : \\"fake-value\\"',
                "=x",
                " string",
                "\u2000abc",
                "\u000babc",
                "='xy zz'",
            ),
        ):
            item = prefix + key + suffix
            self.assertEqual(redact.text(item), original(item), repr(item))
        samples = [
            "Bearer\ttoken",
            "beAreR Example",
            "x://a@host",
            "i://j@",
            "AKIA" + "Q" * 16,
            "ghs_" + "Q" * 20,
            "github_pat_" + "X" * 20,
            "sk-" + "a" * 16,
            "-----BEGIN PRIVATE KEY-----\nexample\n-----END PRIVATE KEY-----",
            "-----BEGIN RSA PRIVATE KEY-----\nx",
            "public note",
            "x" * 20100 + "token=fake-value",
        ]
        for value in samples + [" ".join(samples)]:
            for truncate in (True, False):
                self.assertEqual(
                    redact.text(value, truncate=truncate), original(value, truncate)
                )
