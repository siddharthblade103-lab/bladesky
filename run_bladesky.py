import os
import sys


if __name__ == "__main__":
    repository = os.path.dirname(os.path.abspath(__file__))
    if repository not in sys.path:
        sys.path.insert(0, repository)
    from bladesky.gui import main

    main()
