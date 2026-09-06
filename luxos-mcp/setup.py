#!/usr/bin/python3

# luxos-mcp: MCP server exposing LuxOS system information to AI agents
# Copyright (C) 2024-2025 LuxOS, Inc.
#
# This file is part of `luxos-mcp`.
#
# `luxos-mcp` is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# `luxos-mcp` is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along
# with `luxos-mcp`; if not, write to the Free Software Foundation, Inc.,
# 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.

"""
Install `luxos_mcp`.
"""

import sys
if sys.version_info < (3, 6):
    sys.exit('ERROR: `luxos_mcp` requires Python 3.6 or newer')

from setuptools import setup

import luxos_mcp


setup(
    name='luxos-mcp',
    version=luxos_mcp.__version__,
    description='MCP server exposing LuxOS system information to AI agents',
    url='https://git.obsrh.life/stephen/LuxOS',
    author='LuxOS, Inc.',
    author_email='dev@luxos.com',
    license='GPLv2+',
    packages=['luxos_mcp'],
    scripts=['luxos-mcp'],
)
