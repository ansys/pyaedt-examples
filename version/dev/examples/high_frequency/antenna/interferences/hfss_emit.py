# # HFSS to EMIT Coupling
#
# This example shows how to link an HFSS design
# to EMIT and model RF interference among various components.
#
# <img src="_static/emit_hfss.png" width="400">
#
# > **Note:** This example uses the ``Cell Phone RFI Desense``
# > project that is available with the AEDT installation in the
# > ``\Examples\EMIT\`` directory.
#
# Keywords: **EMIT**, **Coupling**.

# ## Prerequisites
#
# ### Perform imports

# +
import shutil
import tempfile
import time
from pathlib import Path

import ansys.aedt.core
from ansys.aedt.core.emit_core.emit_constants import ResultType, TxRxMode
from ansys.aedt.core.emit_core.results.interaction_domain import InteractionDomain
from ansys.aedt.core.generic.general_methods import env_path

# -

# ### Define constants
# Constants help ensure consistency and avoid repetition throughout the example.

AEDT_VERSION = "2027.1"
NG_MODE = False  # Open AEDT UI when it is launched.

# ### Create temporary directory
#
# Create a temporary working directory.
# The name of the working folder is stored in ``temp_folder.name``.
#
# > **Note:** The final cell in the notebook cleans up the temporary folder. If you want to
# > retrieve the AEDT project and data, do so before executing the final cell in the notebook.

temp_folder = tempfile.TemporaryDirectory(suffix=".ansys")
example_project = (
    Path(env_path(AEDT_VERSION))
    / "Examples"
    / "EMIT"
    / "Cell Phone RFI Desense.aedtz"
)
project_name = shutil.copy2(example_project, temp_folder.name)

# ### Launch application
#
# Launch AEDT with EMIT and open the project on the specified version and in
# the specified graphical mode.

aedtapp = ansys.aedt.core.Emit(
    project=project_name,
    version=AEDT_VERSION,
    non_graphical=NG_MODE,
    new_desktop=True,
)

# ## Model Preparation
#
# ### Copy the example archive
#
# Copy the archived EMIT and HFSS example project from the AEDT installation
# to the temporary working directory.
#
# > **Note:** The HFSS design from the installed example
# > used to model the RF environment
# > has been pre-solved. The archive includes the required result files, which
# > EMIT uses to calculate RF interference between transceivers.

# ### Create and connect EMIT components
#
# Create two radios with antennas connected to each one.

rad1, ant1 = aedtapp.schematic.create_radio_antenna("Bluetooth Low Energy (LE)")
rad2, ant2 = aedtapp.schematic.create_radio_antenna("Bluetooth Low Energy (LE)")

# ### Define coupling among RF systems
#
# Link and update coupling among the RF systems.

for link in aedtapp.couplings.linkable_design_names:
    aedtapp.couplings.add_link(link)
    print('linked "' + link + '".')

for link in aedtapp.couplings.coupling_names:
    aedtapp.couplings.update_link(link)
    print('linked "' + link + '".')

# ### Run analysis
#
# Run the EMIT simulation to calculate RF interference.

if AEDT_VERSION > "2023.1":
    rev = aedtapp.results.analyze()

# ## Postprocess
#
# Evaluate the worst-case EMI between the two Bluetooth radios.

if AEDT_VERSION > "2023.1":
    rx_bands = rev.get_band_names(radio_node=rad1, tx_rx_mode=TxRxMode.RX)
    tx_bands = rev.get_band_names(radio_node=rad2, tx_rx_mode=TxRxMode.TX)
    if AEDT_VERSION == "2027.1":
        domain = InteractionDomain(aedtapp)
    else:
        domain = aedtapp.results.interaction_domain()
    domain.set_receiver(rad1.name, rx_bands[0], -1)
    domain.set_interferer(rad2.name, tx_bands[0])
    interaction = rev.get_simulation().run(domain)
    worst = interaction.get_worst_instance(ResultType.EMI)
    if worst.has_valid_values():
        emi = worst.get_value(ResultType.EMI)
        print("Worst case interference is: {} dB".format(emi))

# ## Finish
#
# ### Save the project

aedtapp.save_project()
aedtapp.release_desktop()
# Wait 3 seconds to allow AEDT to shut down before cleaning the temporary directory.
time.sleep(3)

# ### Clean up
#
# All project files are saved in the folder ``temp_folder.name``.
# If you've run this example as a Jupyter notebook, you
# can retrieve those project files. The following cell
# removes all temporary files, including the project folder.

temp_folder.cleanup()
