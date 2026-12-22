# Configuration file for the Sphinx_PyAEDT documentation builder.

# -- Project information -----------------------------------------------------
import datetime
import os
import re
import shutil
import traceback
from importlib import import_module
from pathlib import Path
from pprint import pformat

import numpy as np
import pyvista
from ansys_sphinx_theme import (
    ansys_favicon,
    ansys_logo_white,
    ansys_logo_white_cropped,
    latex,
    watermark,
)
from docutils import nodes
from docutils.parsers.rst import Directive
from sphinx import addnodes
from sphinx.application import Sphinx
from sphinx.builders.latex import LaTeXBuilder
from sphinx.config import Config
from sphinx.util import logging

os.environ["PYAEDT_NON_GRAPHICAL"] = "1"
os.environ["PYAEDT_DOC_GENERATION"] = "1"
os.environ["PYANSYS_VISUALIZER_HTML_BACKEND"] = "true"

LaTeXBuilder.supported_image_types = ["image/png", "image/pdf", "image/svg+xml"]

logger = logging.getLogger(__name__)
# NOTE: Uncomment to allow debug level logs
# logger.setLevel(logging.LEVEL_NAMES["DEBUG"])
path = Path(__file__).parent.parent.parent / "examples"
EXAMPLES_DIRECTORY = path.resolve()
ORIGINAL_EXAMPLES: dict[Path, list[str]] = {}
REPOSITORY_NAME = "pyaedt-examples"
USERNAME = "ansys"
BRANCH = "main"
DOC_PATH = "doc/source"

project = "pyaedt-examples"
copyright = f"(c) 2021 - {datetime.datetime.now().year} ANSYS, Inc. All rights reserved"
author = "Ansys Inc."
cname = os.getenv("DOCUMENTATION_CNAME", "nocname.com")
release = version = "0.1.dev0"


# -- Connect functions (hooks) to Sphinx events  -----------------------------

class PrettyPrintDirective(Directive):
    """Renders a constant using ``pprint.pformat`` and inserts into the document."""

    required_arguments = 1

    def run(self):
        module_path, member_name = self.arguments[0].rsplit(".", 1)

        member_data = getattr(import_module(module_path), member_name)
        code = pformat(member_data, 2, width=68)

        literal = nodes.literal_block(code, code)
        literal["language"] = "python"

        return [addnodes.desc_name(text=member_name), addnodes.desc_content("", literal)]


# Sphinx generic event hooks


def directory_size(directory_path: Path):
    """Compute the size (in mega bytes) of a directory.
    
    Parameters
    ----------
    directory_path : pathlib.Path
        Path to the directory to evaluate.
    """
    res = 0
    for path, _, files in os.walk(directory_path):
        for f in files:
            fp = os.path.join(path, f)
            res += os.stat(fp).st_size
    # Convert in mega bytes
    res /= 1e6
    return res


def copy_examples_structure(app: Sphinx, config: Config):
    """Copy root directory examples structure into the doc/source/examples directory.

    Everything is copied except for python file. This is because we are manually
    converting them into notebook in another Sphinx hook and having both files in
    would raise a lot of sphinx warning while building the documentation.

    Parameters
    ----------
    app : sphinx.application.Sphinx
        Sphinx instance containing all the configuration for the documentation build.
    config : sphinx.config.Config
        Configuration file abstraction.
    """
    destination_dir = Path(app.srcdir, "examples").resolve()
    logger.info(f"Copying examples structures of {EXAMPLES_DIRECTORY} into {destination_dir}.")

    # NOTE: Only remove the examples directory if the workflow isn't tagged as coupling HTML and PDF build.
    if not bool(int(os.getenv("SPHINXBUILD_HTML_AND_PDF_WORKFLOW", "0"))):
        if os.path.exists(destination_dir):
            size = directory_size(destination_dir)
            logger.info(f"Directory {destination_dir} ({size} MB) already exist, removing it.")
            shutil.rmtree(destination_dir, ignore_errors=True)
            logger.info("Directory removed.")

    ignore_python_files = lambda _, files: [file for file in files if file.endswith(".py")]
    shutil.copytree(EXAMPLES_DIRECTORY, destination_dir, ignore=ignore_python_files, dirs_exist_ok=True)
    logger.info("Copy performed.")


def copy_script_examples(app: Sphinx, exception: None | Exception):
    """Copy root directory examples script into Sphinx application out directory.
    
    This is required to allow users to download python scripts in the admonition.

    Parameters
    ----------
    app : sphinx.application.Sphinx
        Sphinx instance containing all the configuration for the documentation build.
    exception : None or Exception
        Exception raised during the build process.
    """
    def extract_example_name(exception: Exception) -> str | None:
        """Extract the example file name from an exception if any."""
        exception_message = "".join(traceback.format_exception(exception))
        match = re.search(r"(examples[\\\/].*?\.ipynb):", exception_message)
        if match:
            return match.group(1).replace("\\", "/")

    if exception is not None:
        logger.warning("An error occurred during the build process, skipping the copy of script examples.")
        example_name = extract_example_name(exception)
        if example_name is not None:
            logger.warning(f"Error occurred in example {example_name}.")
        return

    destination_dir = Path(app.outdir, "examples").resolve()
    logger.info(f"Copying script examples into out directory {destination_dir}.")

    EXAMPLES = EXAMPLES_DIRECTORY.glob("**/*.py")
    for example in EXAMPLES:
        example_path = str(example).split("examples" + os.sep)[-1]
        out_example_path = destination_dir / example_path
        logger.debug(f"Example {example} is being copied into {out_example_path}.")

        if not out_example_path.parent.exists():
            out_example_path.parent.mkdir(parents=True)

        shutil.copyfile(example, out_example_path)

    logger.info("Copy performed.")


def adjust_image_path(app: Sphinx, docname, source):
    """Adjust the HTML label used to insert images in the examples.

    The following path makes the examples in the root directory work:
    # <img src="../../doc/source/_static/diff_via.png" width="500">
    However, examples fail when used through the documentation build because
    reaching the associated path should be "../../_static/diff_via.png".
    Indeed, the directory ``_static`` is automatically copied into the output directory
    ``_build/html/_static``.

    Parameters
    ----------
    app : sphinx.application.Sphinx
        Sphinx instance containing all the configuration for the documentation build.
    """
    # Get the full path to the document
    docpath = os.path.join(app.srcdir, docname)

    # Check if this is a PY example file
    if not os.path.exists(docpath + ".py") or not docname.startswith("examples"):
        return

    logger.info(f"Changing HTML image path in '{docname}.py' file.")
    source[0] = source[0].replace("../../doc/source/_static", "../../_static")


def check_pandoc_installed(app: Sphinx, config: Config):
    """Ensure that pandoc is installed
    
    Parameters
    ----------
    app : sphinx.application.Sphinx
        Sphinx instance containing all the configuration for the documentation build.
    config : sphinx.config.Config
        Configuration file abstraction.
    """
    import pypandoc

    try:
        pandoc_path = pypandoc.get_pandoc_path()
        pandoc_dir = os.path.dirname(pandoc_path)
        if pandoc_dir not in os.environ["PATH"].split(os.pathsep):
            logger.info("Pandoc directory is not in $PATH.")
            os.environ["PATH"] += os.pathsep + pandoc_dir
            logger.info(f"Pandoc directory '{pandoc_dir}' has been added to $PATH")
    except OSError:
        logger.error("Pandoc was not found, please add it to your path or install pypandoc-binary")


# NOTE: The list of skipped files requires to be updated every time a new example
# with GIF content is created or removed.
def skip_gif_examples_to_build_pdf(app: Sphinx):
    """Callback function for builder-inited event.

    Add examples showing GIF to the list of excluded files when building PDF files.

    Parameters
    ----------
    app :
        The application object representing the Sphinx process.
    """
    if app.builder.name == "latex":
        logger.info("Examples with animations are skipped when building with latex.")
        app.config.exclude_patterns.extend(
            [
                r".*resistance\.py",
                r".*time_domain\.py",
                r".*transient_winding\.py",
                r".*coaxial_hfss_icepak\.py",
                r".*mri\.py",
            ]
        )


def remove_examples(app: Sphinx, exception: None | Exception):
    """Remove the doc/source/examples directory created during documentation build.

    Parameters
    ----------
    app : sphinx.application.Sphinx
        Sphinx instance containing all the configuration for the documentation build.
    """
    # NOTE: Only remove the examples if the workflow isn't tagged as coupling HTML and PDF build.
    if not bool(int(os.getenv("SPHINXBUILD_HTML_AND_PDF_WORKFLOW", "0"))):
        destination_dir = Path(app.srcdir) / "examples"
        size = directory_size(destination_dir)
        logger.info(f"Removing directory {destination_dir} ({size} MB).")
        shutil.rmtree(destination_dir, ignore_errors=True)
        logger.info("Directory removed.")


def remove_doctree(app: Sphinx, exception: None | Exception):
    """Remove the .doctree directory created during the documentation build.

    Parameters
    ----------
    app : sphinx.application.Sphinx
        Sphinx instance containing all the configuration for the documentation build.
    exception : None or Exception
        Exception raised during the build process.
    """
    # NOTE: Only remove the doctree if the workflow isn't tagged as coupling HTML and PDF build.
    if not bool(int(os.getenv("SPHINXBUILD_HTML_AND_PDF_WORKFLOW", "0"))):
        size = directory_size(app.doctreedir)
        logger.info(f"Removing doctree {app.doctreedir} ({size} MB).")
        shutil.rmtree(app.doctreedir, ignore_errors=True)
        logger.info("Doctree removed.")


def restore_license_headers(app: Sphinx, exception: None | Exception):
    """Restore original example scripts modified by remove_license_headers.

    This hook is intentionally not gated on the SPHINXBUILD_HTML_AND_PDF_WORKFLOW env var:
    Both the HTML and the PDF sphinx-build invocations must operate on the original files,
    so restore runs unconditionally after each.

    Parameters
    ----------
    app : sphinx.application.Sphinx
        Sphinx instance containing all the configuration for the documentation build.
    exception : None or Exception
        Exception raised during the build process.
    """
    logger.info("Restoring license headers in example scripts")
    for path, original in ORIGINAL_EXAMPLES.items():
        try:
            with open(path, "w", encoding="utf-8") as file:
                file.writelines(original)
        except OSError as error:
            logger.error(f"Failed to restore {path}: {error}")

    ORIGINAL_EXAMPLES.clear()
    logger.info("License headers restored.")


def remove_license_headers(app: Sphinx, config: Config):
    """Remove the license headers from the example scripts.
    
    Parameters
    ----------
    app : sphinx.application.Sphinx
        Sphinx instance containing all the configuration for the documentation build.
    config : sphinx.config.Config
        Configuration file abstraction.
    """

    logger.info("Removing license headers from the example scripts...")

    # Read the license file of the project
    path_license_file = Path(__file__).parent.parent.parent / "LICENSE"
    license_content = " ".join(path_license_file.read_text().split())

    example_scripts = list(EXAMPLES_DIRECTORY.glob("**/*.py"))
    count_removed_headers = 0

    for example in example_scripts:
        license_header = False
        example_no_license = []

        # Read the content of the example script
        with open(example, "r", encoding="utf-8") as file:
            example_content = file.readlines()

        # Then clear lines corresponding to the license header
        for line_id, line in enumerate(example_content):
            if line.startswith("#"):
                line = line.lstrip("#").strip()
                if line != "":
                    if line in license_content or line.startswith(("Copyright", "SPDX")):
                        license_header = True
                        continue
                    else:
                        example_no_license = example_content[line_id:]
                        break
                else: 
                    continue
            elif line.strip() == "":
                if license_header:
                    continue
                else:
                    example_no_license = example_content[line_id:]
                    break
            else:
                example_no_license = example_content[line_id:]
                break

        # If the license header was detected, rewrite the example script without the corresponding lines.
        # Also store the original script to restore it in the restore_license_headers hook.
        if license_header:
            with open(example, "w", encoding="utf-8") as file:
                file.writelines(example_no_license)
            count_removed_headers += 1
            ORIGINAL_EXAMPLES[example] = example_content
            logger.debug(f"Removed license header in file {example}")

    logger.info(f"Removed license header in {count_removed_headers} example scripts.")


def convert_examples_into_notebooks(app):
    """Convert light style script into notebooks and disable execution if needed."""
    import subprocess

    import nbformat

    logger.info("Converting examples into notebooks and disabling execution if needed...")

    DESTINATION_DIR = Path(app.srcdir, "examples").resolve()
    EXAMPLES = list(EXAMPLES_DIRECTORY.glob("**/*.py"))
    STATIC_EXAMPLES_TO_NOT_EXECUTE = (
        "template.py",
        "gui_manipulation.py",
        "electrothermal.py",
        "dcir_hfss.py",
        # GitHub CI/CD Pipeline fails to run lumped_element.py but it runs locally.
        "lumped_element.py",
        # GitHub CI/CD Pipeline fails to run distributed_filter.py but it runs locally.
        "distributed_filter.py",
        # GitHub CI/CD Pipeline randomly fails to run field_export.py but it runs locally.
        "field_export.py",
        "component_conversion.py",
        # GitHub CI/CD Pipeline randomly fails to with Emit API.
        "antenna.py",
        "hfss_emit.py",
        # OSMX is currently failing in the CICD
        "city.py",
        # GitHub CI/CD Pipeline fails to run rlc_filter.py in non-graphical mode.
        "rlc_filter.py",
        # GitHub CI/CD Pipeline fails to run antenna_parametrics_5G.py in 2027R1.
        "antenna_parametrics_5G.py"
    )

    unchanged_examples = []
    changed_raw = os.environ.get('ON_CI_CHANGED_EXAMPLES', '')
    if changed_raw:
        changed_examples = [Path(f.strip()).name for f in changed_raw.split(",")]
        # Do not limit to modification and extend to new examples
        unchanged_examples = [p.name for p in EXAMPLES if p.name not in changed_examples]
    
    # Temporary manual addition to ensure that the example is running correctly.
    # NOTE: This should either be removed or the example should be removed from STATIC_EXAMPLES_TO_NOT_EXECUTE
    if 'lumped_element.py' in unchanged_examples:
        unchanged_examples.remove('lumped_element.py')

    EXAMPLES_TO_NOT_EXECUTE = list(set(STATIC_EXAMPLES_TO_NOT_EXECUTE) | set(unchanged_examples))

    # NOTE: Only convert the examples if the workflow isn't tagged as coupling HTML and PDF build.
    if not bool(int(os.getenv("SPHINXBUILD_HTML_AND_PDF_WORKFLOW", "0"))) or app.builder.name == "html":
        count = 0
        for example in EXAMPLES:
            count += 1
            example_path = str(example).split("examples" + os.sep)[-1]
            notebook_path = example_path.replace(".py", ".ipynb")
            output = subprocess.run(
                [
                    "jupytext",
                    "--to",
                    "ipynb",
                    str(example),
                    "--output",
                    str(DESTINATION_DIR / notebook_path),
                ],
                capture_output=True,
            )
            logger.debug(f"Converted {example} to {DESTINATION_DIR / notebook_path}")

            if output.returncode != 0:
                logger.error(f"Error converting {example} to script")
                logger.error(output.stderr)

            # Disable execution if required
            basename = os.path.basename(example)
            if basename in EXAMPLES_TO_NOT_EXECUTE:
                logger.warning(f"Disable execution of example {basename}")
                with open(str(DESTINATION_DIR / notebook_path), "r") as f:
                    nb = nbformat.read(f, as_version=nbformat.NO_CONVERT)
                if "nbsphinx" not in nb.metadata:
                    nb.metadata["nbsphinx"] = {}
                nb.metadata["nbsphinx"]["execute"] = "never"
                with open(str(DESTINATION_DIR / notebook_path), "w", encoding="utf-8") as f:
                    nbformat.write(nb, f)
            else:
                logger.debug(f"Keeping execution of example {basename}")

        if count == 0:
            logger.warning("No python examples found to convert to scripts")
        else:
            logger.info(f"Converted {count} python examples to scripts")


def _format_duration(seconds: float) -> str:
    """Format seconds as a human-readable string."""
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, secs = divmod(seconds, 60)
    if minutes < 60:
        return f"{int(minutes)}m {secs:.0f}s"
    hours, minutes = divmod(minutes, 60)
    return f"{int(hours)}h {int(minutes)}m {secs:.0f}s"


def patch_notebook_parser_with_timer():
    """Monkey-patch nbsphinx.NotebookParser.parse to log wall-clock time per notebook.

    Each notebook parse (which includes kernel execution) is timed and the
    duration is printed immediately to stdout so it is visible in CI streaming
    logs. At the end of the build the ``build-finished`` hook writes a
    Markdown table to ``$GITHUB_STEP_SUMMARY``.

    It returns the ``build-finished`` hook that writes the timing summary.
    """
    import time

    import nbsphinx

    # Shared registry: docname -> elapsed seconds
    _timings: dict[str, float] = {}

    _original_parse = nbsphinx.NotebookParser.parse

    def _timed_parse(self, inputstring, document):
        env = document.settings.env
        docname = env.docname
        t0 = time.monotonic()
        _original_parse(self, inputstring, document)
        elapsed = time.monotonic() - t0
        _timings[docname] = elapsed

    nbsphinx.NotebookParser.parse = _timed_parse

    def _write_timing_summary(app, exception):
        """Write the full timing table to $GITHUB_STEP_SUMMARY."""
        # In the HTML+PDF workflow on CI, skip the summary for the PDF (latex) build
        # to avoid printing the Top 10 table twice (once per sphinx-build invocation).
        if (
            bool(int(os.getenv("SPHINXBUILD_HTML_AND_PDF_WORKFLOW", "0")))
            and app.builder.name == "latex"
        ):
            logger.info("[timing] Skipping timing summary for PDF build in HTML+PDF workflow.")
            return

        if not _timings:
            logger.warning("[timing] No notebooks were timed.")
            return
        sorted_timings = sorted(_timings.items(), key=lambda x: x[1], reverse=True)
        total = sum(t for _, t in sorted_timings)

        top_n = [item for item in sorted_timings if item[1] >= 60][:10]

        lines = [
            "## Top 10 slowest notebooks (>= 1 min)",
            "",
            f"**Total:** {_format_duration(total)} across {len(sorted_timings)} notebook(s)",
            "",
            "| Rank | Notebook | Duration |",
            "|------|----------|----------|",
        ]
        for rank, (doc, secs) in enumerate(top_n, start=1):
            slow = " SLOW" if secs > 300 else ""
            lines.append(f"| {rank} | `{doc}` | **{_format_duration(secs)}**{slow} |")
        lines.append("")
        report = "\n".join(lines)

        # Top-N slowest summary printed to CI log
        summary_lines = [
            "",
            "=" * 60,
            f"TOP {len(top_n)} SLOWEST NOTEBOOKS",
            "=" * 60,
        ]
        for rank, (doc, secs) in enumerate(top_n, start=1):
            slow = " SLOW (more than 5 minutes)" if secs > 300 else ""
            summary_lines.append(f"  {rank:>2}. {_format_duration(secs):>10}  {doc}{slow}")
        summary_lines.append("=" * 60)
        summary_lines.append("")
        print("\n".join(summary_lines), flush=True)

        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary_path:
            with open(summary_path, "a", encoding="utf-8") as fh:
                fh.write(report + "\n")
            logger.info("[timing] Notebook timing summary written to GITHUB_STEP_SUMMARY.")
        else:
            logger.info(report)

    return _write_timing_summary


def setup(app):
    """Run different hook functions during the documentation build."""
    app.add_directive("pprint", PrettyPrintDirective)
    # Configuration inited hooks
    app.connect("config-inited", check_pandoc_installed)
    app.connect("config-inited", copy_examples_structure)
    app.connect("config-inited", remove_license_headers)
    # Builder inited hooks
    app.connect("builder-inited", convert_examples_into_notebooks)
    app.connect("builder-inited", skip_gif_examples_to_build_pdf)
    # Source read hook
    app.connect("source-read", adjust_image_path)
    # Build finished hooks
    if bool(os.environ.get("ON_CI", "")):
        app.connect("build-finished", patch_notebook_parser_with_timer())
    app.connect("build-finished", restore_license_headers)
    app.connect("build-finished", remove_examples)
    app.connect("build-finished", remove_doctree)
    app.connect("build-finished", copy_script_examples)


# -- General configuration ---------------------------------------------------

# Add any extension module names here as strings.
extensions = [
    "sphinx.ext.graphviz",
    "sphinx.ext.mathjax",
    "sphinx.ext.inheritance_diagram",
    "sphinx.ext.intersphinx",
    "sphinx.ext.autodoc",
    "sphinx.ext.todo",
    "sphinx.ext.autosummary",
    "sphinx.ext.coverage",
    "sphinx_copybutton",
    "sphinx_design",
    "nbsphinx",
    "recommonmark",
    "numpydoc",
]

# Intersphinx mapping
intersphinx_mapping = {
    "python": ("https://docs.python.org/3.11", None),
    "scipy": ("https://docs.scipy.org/doc/scipy/reference", None),
    "numpy": ("https://numpy.org/devdocs", None),
    "matplotlib": ("https://matplotlib.org/stable", None),
    "imageio": ("https://imageio.readthedocs.io/en/stable", None),
    "pandas": ("https://pandas.pydata.org/pandas-docs/stable", None),
    "pytest": ("https://docs.pytest.org/en/stable", None),
}

toc_object_entries_show_parents = "hide"

html_show_sourcelink = True

# numpydoc configuration
numpydoc_use_plots = True
numpydoc_show_class_members = False
numpydoc_xref_param_type = True
numpydoc_validate = True
numpydoc_validation_checks = {
    # general
    "GL06",  # Found unknown section
    "GL07",  # Sections are in the wrong order.
    "GL08",  # The object does not have a docstring
    "GL09",  # Deprecation warning should precede extended summary
    "GL10",  # reST directives {directives} must be followed by two colons
    # Return
    "RT04",  # Return value description should start with a capital letter"
    "RT05",  # Return value description should finish with "."
    # Summary
    "SS01",  # No summary found
    "SS02",  # Summary does not start with a capital letter
    "SS03",  # Summary does not end with a period
    "SS04",  # Summary contains heading whitespaces
    "SS05",  # Summary must start with infinitive verb, not third person
    # Parameters
    "PR10",  # Parameter "{param_name}" requires a space before the colon
    # separating the parameter name and type",
}

# Copy button customization ---------------------------------------------------
# exclude traditional Python prompts from the copied code
copybutton_prompt_text = r">>> ?|\.\.\. "
copybutton_prompt_is_regexp = True

# The language for content autogenerated.
language = "en"

# List of patterns, relative to source directory, that match files and
# directories to ignore when looking for source files.
# This pattern also affects html_static_path and html_extra_path.
exclude_patterns = [
    "conf.py",
]

# -- Options for HTML output -------------------------------------------------

source_suffix = {".rst": "restructuredtext", ".md": "markdown"}

# The master toctree document.
master_doc = "index"

# The name of the Pygments (syntax highlighting) style to use.
pygments_style = "sphinx"

# NbSphinx customization

# Execute notebooks before conversion
nbsphinx_execute = "always"

# Allow errors to help debug
nbsphinx_allow_errors = False

# Define static thumbnails
nbsphinx_thumbnails = {}


# Define custom notebook format
nbsphinx_custom_formats = {
    ".py": ["jupytext.reads", {"fmt": ""}],
}

# Define prolog and epilog

nbsphinx_prolog = """

.. admonition:: Download this example

    Download this example as a `Jupyter Notebook <{examples_url}/version/dev/{notebook_path}>`_
    or as a `Python script <{examples_url}/version/dev/{python_script_path}>`_.

----
""".format(
    examples_url=f"https://{cname}",
    notebook_path="{{ env.docname }}.ipynb",
    python_script_path="{{ env.docname }}.py",
)

nbsphinx_epilog = """
----

.. admonition:: Download this example

    Download this example as a `Jupyter Notebook <{examples_url}/version/dev/{notebook_path}>`_
    or as a `Python script <{examples_url}/version/dev/{python_script_path}>`_.

""".format(
    examples_url=f"https://{cname}",
    notebook_path="{{ env.docname }}.ipynb",
    python_script_path="{{ env.docname }}.py",
)

# Pyvista customization

# Must be less than or equal to the XVFB window size
pyvista.global_theme["window_size"] = np.array([1024, 768])

# Save figures in specified directory
pyvista.FIGURE_PATH = os.path.join(os.path.abspath("./images/"), "auto-generated/")
if not os.path.exists(pyvista.FIGURE_PATH):
    os.makedirs(pyvista.FIGURE_PATH)

# -- Options for HTML output -------------------------------------------------
html_short_title = html_title = "PyAEDT Examples"
html_theme = "ansys_sphinx_theme"
html_favicon = ansys_favicon

html_context = {
    "display_github": True,  # Integrate GitHub
    "github_user": USERNAME,
    "github_repo": REPOSITORY_NAME,
    "github_version": BRANCH,
    "doc_path": DOC_PATH,
}

# specify the location of your github repo
html_theme_options = {
    "logo": "ansys",
    "github_url": f"https://github.com/{USERNAME}/{REPOSITORY_NAME}",
    "show_prev_next": False,
    "collapse_navigation": True,
    "use_edit_page_button": True,
    "show_breadcrumbs": True,
    "additional_breadcrumbs": [
        ("PyAnsys", "https://docs.pyansys.com/"),
        ("PyAEDT", "https://aedt.docs.pyansys.com/"),
    ],
    "icon_links": [
        {
            "name": "Support",
            "url": f"https://github.com/{USERNAME}/{REPOSITORY_NAME}/discussions",
            "icon": "fa fa-comment fa-fw",
        },
    ],
}

html_static_path = ["_static"]

# These paths are either relative to html_static_path or fully qualified paths (eg. https://...)
html_css_files = [
    "css/custom.css",
    "css/highlight.css",
]

# Extra JavaScript files to include in the HTML output. They are included to ensure that
# the download button in the admonition is working correctly.
html_js_files = [
    "js/download_notebooks.js",
]

# -- Options for LaTeX output ------------------------------------------------
# additional logos for the latex coverpage
latex_additional_files = [watermark, ansys_logo_white, ansys_logo_white_cropped]

# change the preamble of latex with customized title page
# variables are the title of pdf, watermark
latex_elements = {"preamble": latex.generate_preamble(html_title)}

# Grouping the document tree into LaTeX files. List of tuples
# (source start file, target name, title,
#  author, documentclass [howto, manual, or own class]).
latex_documents = [
    (
        master_doc,
        f"{project}.tex",
        f"{project} documentation",
        author,
        "manual",
    ),
]
