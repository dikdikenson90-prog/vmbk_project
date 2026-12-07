# Panasonic KX-NS Call Recording Backup Parser & Packer
# Copyright (c) 2020-present Lans Stranger
# Licensed under the MIT License (see LICENSE file for details)

class InvalidVmbkError(ValueError):
    """Exception raised when the structure, sizes, or signatures of a VMBK file are invalid."""
    pass
