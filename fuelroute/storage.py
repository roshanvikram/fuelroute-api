"""Static files storage for production."""

from whitenoise.storage import CompressedManifestStaticFilesStorage


class StaticStorage(CompressedManifestStaticFilesStorage):
    """Hash + compress static files, and also rewrite ES module imports.

    Without the rewrite, ``import ... from "./common.js"`` inside a hashed module would
    load the *unhashed* copy, giving two instances of the same module on one page.
    """

    support_js_module_import_aggregation = True
