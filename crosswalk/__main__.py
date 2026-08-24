"""``python -m crosswalk`` -> build the sweep × fix-list crosswalk report.

Thin entrypoint that delegates to :func:`crosswalk.sweep_merge.main`, so the
default action of the package is the thing you almost always want: regenerate
``reports/crosswalk.html`` from the bundled data snapshots.
"""

from .sweep_merge import main

if __name__ == "__main__":
    main()
