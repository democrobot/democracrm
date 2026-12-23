from django.test.runner import DiscoverRunner

# The project's own apps. `manage.py test` with no labels runs these, so
# folders that aren't installed apps (such as the unfinished organizing app)
# aren't picked up by discovery.
LOCAL_APPS = ['core', 'data', 'lobbying']

# Tests that reach the internet or need large downloaded files. They're left
# out of a plain run; ask for them with `manage.py test --tag network` or
# `--tag external_data`.
OPT_IN_TAGS = {'network', 'external_data'}


class ProjectTestRunner(DiscoverRunner):
    def __init__(self, *args, tags=None, exclude_tags=None, **kwargs):
        exclude_tags = set(exclude_tags or [])
        exclude_tags |= OPT_IN_TAGS - set(tags or [])
        super().__init__(*args, tags=tags, exclude_tags=exclude_tags, **kwargs)

    def build_suite(self, test_labels=None, **kwargs):
        return super().build_suite(test_labels or LOCAL_APPS, **kwargs)
