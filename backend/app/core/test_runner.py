from django.test.runner import DiscoverRunner


class ProjectDiscoverRunner(DiscoverRunner):
    """Default discovery to the `app` package so `manage.py test` works from the repo root."""

    def build_suite(self, test_labels=None, extra_tests=None, **kwargs):
        if not test_labels:
            test_labels = ["app"]
        return super().build_suite(
            test_labels=test_labels, extra_tests=extra_tests, **kwargs
        )
