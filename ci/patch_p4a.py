#!/usr/bin/env python3
"""Patch python-for-android master for the R1 (Android 5.1 / ARMv7) build.

Called in .github/workflows/build.yml right after p4a is cloned and before
buildozer runs.  All edits are idempotent (guarded by a marker) and self-check
their anchors, so a p4a upstream change fails the build loudly instead of
silently producing a broken APK.

Why this is needed:
  p4a installs pure-Python wheels with host pip (`pip download --target`).
  Wheels such as pydantic 1.10.13 ship cython-compiled *.so built for the
  x86_64 *host*.  Those .so files are copied into the Android bundle and shadow
  the pure .py fallback, so on the R1's ARM CPU import fails with a bad ELF
  class.  The device-side fix was to delete pydantic/*.so by hand via run-as;
  here we make the build strip them automatically for every clean build.
"""
import io
import os
import sys


def main():
    if len(sys.argv) != 2:
        print("usage: patch_p4a.py <p4a_dir>")
        return 2

    p4a_dir = sys.argv[1]
    recipe = os.path.join(p4a_dir, "pythonforandroid", "recipe.py")
    if not os.path.isfile(recipe):
        print("FATAL: recipe.py not found at " + recipe)
        return 1

    with io.open(recipe, encoding="utf-8") as f:
        src = f.read()

    marker = "# R1PATCH: strip host-arch .so"
    if marker in src:
        print("recipe.py already patched, skipping")
        return 0

    anchor = (
        "            )\n"
        "\n"
        "    def get_hostrecipe_env(self, arch=None):"
    )
    count = src.count(anchor)
    if count != 1:
        print("FATAL: recipe.py anchor count = %d (expected 1)" % count)
        return 1

    insert = (
        "            )\n"
        "            " + marker + "\n"
        "            # pydantic==1.10.13 wheel ships x86_64 cython .so built by\n"
        "            # host pip.  On the R1's ARM CPU those shadow the pure .py\n"
        "            # fallback and crash with bad ELF class.  Scope strictly to\n"
        "            # pydantic/ so we never remove genuine NDK-built ARM .so\n"
        "            # from recipes like pyjnius / pillow.\n"
        "            import glob as _rglob, os as _ros\n"
        "            _pyd = _ros.path.join(\n"
        "                self.ctx.get_python_install_dir(arch.arch), 'pydantic')\n"
        "            for _so in _rglob.glob(_ros.path.join(_pyd, '**', '*.so'),\n"
        "                                   recursive=True):\n"
        "                print('R1PATCH: removing host .so ' + _so)\n"
        "                _ros.remove(_so)\n"
        "\n"
        "    def get_hostrecipe_env(self, arch=None):"
    )

    src = src.replace(anchor, insert, 1)
    with io.open(recipe, "w", encoding="utf-8") as f:
        f.write(src)

    # Verify the patch landed and is syntactically plausible.
    with io.open(recipe, encoding="utf-8") as f:
        check = f.read()
    if marker not in check or check.count(marker) != 1:
        print("FATAL: patch verification failed")
        return 1
    compile(check, recipe, "exec")
    print("patched recipe.py: strip host-arch .so from pure-Python wheels")
    return 0


if __name__ == "__main__":
    sys.exit(main())
