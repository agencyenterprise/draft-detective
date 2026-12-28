"""Draft Detective on AWS. See README.md for setup and the stack's config."""

import pulumi

from deploy.settings import load_settings
from deploy.stack import create_stack

for key, value in create_stack(load_settings()).items():
    pulumi.export(key, value)
