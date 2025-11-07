# Configuration file for the Sphinx documentation builder.

import os
import sys
import warnings

# Suppress ALL warnings first
warnings.filterwarnings("ignore")

# Project root
sys.path.insert(0, os.path.abspath('..'))

# Django setup
import os as _os
import django as _django
_os.environ.setdefault("DJANGO_SETTINGS_MODULE", "OVS_Project.settings")
_django.setup()

# -- Project information -----------------------------------------------------
project = 'OVS_Project'
copyright = '2025, EXPRIVIA SPA'
author = 'EXPRIVIA SPA'
release = '0.0.1'

# -- General configuration ---------------------------------------------------
extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.viewcode",
]

# Suppress ALL warnings
suppress_warnings = ["all"]

# Napoleon settings (minimal)
napoleon_google_docstring = True
napoleon_numpy_docstring = False
napoleon_include_init_with_doc = False
napoleon_include_private_with_doc = False
napoleon_use_param = False
napoleon_use_rtype = False

# Autodoc settings - minimal to avoid warnings
autodoc_default_options = {
    "members": True,
    "undoc-members": False,
    "private-members": False,
    "special-members": None,
    "inherited-members": False,
    "show-inheritance": False,
}

autoclass_content = "class"
autodoc_typehints = "none"
autodoc_inherit_docstrings = False
autosummary_generate = False  # Disable autosummary

# Exclude patterns
exclude_patterns = [
    '_build', 
    'Thumbs.db', 
    '.DS_Store',
    '**/migrations/**',
]

# Templates and static files
templates_path = ['_templates']
html_static_path = ['_static']

# -- Options for HTML output -------------------------------------------------
html_theme = 'sphinx_rtd_theme'

# -- Options for LaTeX output ------------------------------------------------
latex_engine = 'pdflatex'
latex_elements = {
    'papersize': 'a4paper',
    'pointsize': '10pt',
}