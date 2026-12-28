# PyAEDT Examples

This repository holds examples for PyAEDT.

## Manual documentation builds

Use **Actions > Manual documentation build > Run workflow** and select the
repository branch or tag to build. The workflow creates an HTML artifact and,
optionally, a PDF artifact; it does not deploy either artifact. PDF generation
has a 30-minute timeout, and the HTML artifact is uploaded first.

Leave the PyAEDT and PyEDB inputs blank to use the locked versions. To override
either version, enter a PyPI version such as `1.0.0` or a Git branch, tag, or
commit using the `git:` prefix, for example `git:main` or `git:v1.0.0`. When
an override is used, documentation dependencies are resolved again while any
unspecified PyAEDT or PyEDB version remains locked.

## Guidelines for contribution

The following guidelines help ensure that the examples are consistent, easy to read and maintain:

- Use lower case with underscore for variables, functions and methods.
- Variable instances should use lower case with underscore.
  For example:
  ```
     m2d = Maxwell2d()
     hfss = Hfss() 
  ```
- Explicitly use the named arguments when calling methods or functions. For example:
  ```
     m3d.modeler.create_box(position=[7, 4, 22], 
                            dimensions_list=[10, 5, 30], 
                            name="Magnet", 
                            matname="copper")
  ```
- Keep the syntax in your example simple and easy to read. For example, the logic required for your example may already exist in ``pyaedt`` or other installed packages.
- Install [pre-commit](https://pre-commit.com/) to help identify simple issues before submitting your code for review.
  ```
     pre-commit run --all-files
  ```
- Use the ``tempfile`` module to create and clean up the folder where your example will read and write files:
  ```
     import tempfile
  ```
  Create a temporary folder at the beginning of the example:
  ```
     temp_folder = tempfile.TemporaryDirectory(suffix=".ansys")
  ```
  Remove the temporary folder at the end of the example:
  ```
     temp_folder.cleanup()
  ```
- The examples should be formatted, so they are compatible with 
  [jupytext](https://jupytext.readthedocs.io/en/latest/) using the [light format](https://jupytext.readthedocs.io/en/latest/formats-scripts.html#the-light-format) and can
  be rendered and run in [Jupyter Lab](https://docs.jupyter.org/en/latest/) as Notebook files. Jupyter can be used to ensure correct rendering of markdown, images, and equations.
  ```
     # Install with pip
     pip install -r requirements/requirements_doc.txt
     # Or install using uv lock file
     uv pip install -r requirements/requirements_doc_uv.lock
     jupyter lab
  ```
- You can use this [template](./examples/template.py) to help you start creating a new example 
  for publication here.

  If you're creating an example for publication here, you can open
  the file and render it from within Jupyter  
  using _right click > Open With > Jupytext Notebook_.
