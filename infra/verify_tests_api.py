"""Verify a workspace-owned scan/test job and cross-workspace denial against AWS."""
import sys
from verify_workspaces import main

if __name__ == "__main__":
    sys.argv.insert(1, "--run-tests")
    main()
