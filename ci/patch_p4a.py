#!/usr/bin/env python3
"""Patch python-for-android master for the R1 (Android 5.1 / ARMv7) build.

Called in .github/workflows/build.yml right after p4a is cloned and before
buildozer runs.  All edits are idempotent (guarded by a marker) and self-check
their anchors, so an upstream p4a change fails the build loudly instead of
silently producing a broken APK.

Why this is needed:
  pydantic 1.10.13 has no p4a recipe, so p4a installs it via a generic
  `pip install --target <site-packages>` (see build.py build_recipes).  pip on
  the x86_64 host picks the manylinux wheel, which contains cython-compiled
  *.so for x86_64.  Those .so are copied into the Android bundle and shadow the
  pure-Python fallback, so on the R1's ARM CPU import fails with a bad ELF
  class.  The device-side fix was to delete pydantic/*.so by hand via run-as;
  here we make the build strip them right after the generic pip install, so a
  clean APK works out of the box.
"""
import io
import os
import sys


def patch_file(path, anchor, insert, marker):
    if not os.path.isfile(path):
        print("FATAL: not found: " + path)
        return False
    with io.open(path, encoding="utf-8") as f:
        src = f.read()
    if marker in src:
        print("already patched: " + os.path.basename(path))
        return True
    count = src.count(anchor)
    if count != 1:
        print("FATAL: anchor count = %d in %s (expected 1)" % (count, path))
        return False
    src = src.replace(anchor, insert, 1)
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(src)
    with io.open(path, encoding="utf-8") as f:
        check = f.read()
    if check.count(marker) != 1:
        print("FATAL: patch verification failed in " + path)
        return False
    compile(check, path, "exec")
    print("patched " + os.path.basename(path) + ": strip host-arch pydantic .so")
    return True


def main():
    if len(sys.argv) != 2:
        print("usage: patch_p4a.py <p4a_dir>")
        return 2

    p4a_dir = sys.argv[1]
    build_py = os.path.join(p4a_dir, "pythonforandroid", "build.py")
    marker = "# R1PATCH: strip host-arch pydantic .so"

    anchor = (
        "            ).format(ctx.get_site_packages_dir(arch).replace(\"'\", \"'\\\"'\\\"'\")),\n"
        "                    _env=copy.copy(env))\n"
    )
    insert = (
        "            ).format(ctx.get_site_packages_dir(arch).replace(\"'\", \"'\\\"'\\\"'\")),\n"
        "                    _env=copy.copy(env))\n"
        "\n"
        "        " + marker + "\n"
        "        # pydantic has no recipe; pip on the x86_64 host installs its\n"
        "        # cython .so (manylinux_x86_64) into site-packages.  Those .so\n"
        "        # shadow the pure .py fallback and crash on the R1's ARM CPU.\n"
        "        # Scope strictly to pydantic/ so NDK-built ARM .so (pyjnius,\n"
        "        # pillow, ...) are untouched.\n"
        "        import glob as _rglob, os as _ros\n"
        "        _pyd = _ros.path.join(ctx.get_site_packages_dir(arch), 'pydantic')\n"
        "        for _so in _rglob.glob(_ros.path.join(_pyd, '**', '*.so'),\n"
        "                               recursive=True):\n"
        "            print('R1PATCH: removing host .so ' + _so)\n"
        "            _ros.remove(_so)\n"
    )

    return 0 if patch_file(build_py, anchor, insert, marker) else 1


if __name__ == "__main__":
    sys.exit(main())
