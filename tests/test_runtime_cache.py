import unittest

from server.assistant_api.runtime_cache import cached_runtime_provider


class RuntimeCacheTests(unittest.TestCase):
    def test_same_user_id_returns_identical_runtime(self) -> None:
        def build(user_id: str | None):
            return object()

        runtime_for_user = cached_runtime_provider(build)

        first = runtime_for_user("user-1")
        second = runtime_for_user("user-1")

        self.assertIs(second, first)

    def test_different_user_ids_get_different_runtimes(self) -> None:
        def build(user_id: str | None):
            return object()

        runtime_for_user = cached_runtime_provider(build)

        self.assertIsNot(runtime_for_user("user-1"), runtime_for_user("user-2"))

    def test_none_user_id_is_cached(self) -> None:
        def build(user_id: str | None):
            return object()

        runtime_for_user = cached_runtime_provider(build)

        first = runtime_for_user(None)
        second = runtime_for_user(None)

        self.assertIs(second, first)

    def test_exceeding_max_entries_evicts_least_recently_used_runtime(self) -> None:
        calls: list[str | None] = []

        def build(user_id: str | None):
            calls.append(user_id)
            return object()

        runtime_for_user = cached_runtime_provider(build, max_entries=2)

        first_a = runtime_for_user("a")
        first_b = runtime_for_user("b")
        self.assertIs(runtime_for_user("a"), first_a)

        runtime_for_user("c")

        self.assertIs(runtime_for_user("a"), first_a)
        second_b = runtime_for_user("b")

        self.assertIsNot(second_b, first_b)
        self.assertEqual(calls, ["a", "b", "c", "b"])


if __name__ == "__main__":
    unittest.main()
