# # Heating of a PCB via transition
#
# A high-frequency signal passing through a PCB via transition dissipates power in
# the conductors and dielectric. If heat cannot escape through the board and its
# surroundings, local temperatures can rise, affecting material properties and
# the reliability of the interconnect. An engineer can use an electrothermal model
# to identify where heating occurs and assess the sensitivity to the signal drive
# and cooling assumptions.
#
# **Engineering question:** For a 1 V AC source at 4.38 GHz, how hot do the two
# vias become under the assumed cooling conditions?
#
# The workflow links a four-terminal HFSS via model to Circuit, drives one input
# terminal, and transfers the resulting electromagnetic losses to Mechanical.
# The remaining terminals use the Circuit interface ports' 50-ohm reference
# impedances. The resulting temperatures describe this single-ended test case,
# not a differentially driven channel.
#
# The model uses a simplified convection boundary and does not include the rest
# of the board or an enclosure. The results are illustrative, not a component
# qualification or a substitute for a mesh and thermal boundary study.
#
# Keywords: **PCB**, **via**, **Circuit**, **HFSS**, **Mechanical**, **electrothermal**.

# ## Prerequisites
#
# ### Perform imports

# +
import tempfile
import time
from pathlib import Path

import ansys.aedt.core
from ansys.aedt.core.examples.downloads import download_via_wizard
from IPython.display import Image

# -

# ### Define the operating condition
#
# The downloaded model has an adaptive solution frequency of 4.38 GHz. Use a
# 1 V AC source on one input terminal and matching HFSS and Circuit sweeps that
# include that frequency. The 22 °C ambient temperature and 3 W/(m^2 K) convection
# coefficient are illustrative assumptions; replace them with values appropriate
# to the board environment.

AEDT_VERSION = "2027.1"
NUM_CORES = 4
NG_MODE = False
INPUT_VOLTAGE = "1V"
INPUT_PHASE = "0deg"
SWEEP_START_GHZ = 4.3
SWEEP_STOP_GHZ = 4.38
SWEEP_POINTS = 9
MAX_ADAPTIVE_PASSES = 1
AMBIENT_TEMPERATURE = "22cel"
CONVECTION_COEFFICIENT = 3

# ### Download and open the via model
#
# The model contains two signal vias, PCB layers, and four HFSS terminals.
# Project files are stored in a temporary directory, which the final cell removes.
#
# <img src="_static/hfss_mechanical.png" alt="PCB via transition model with two vias and layered board" width="600">

temp_folder = tempfile.TemporaryDirectory(suffix=".ansys")
project_path = download_via_wizard(local_path=temp_folder.name)

hfss = ansys.aedt.core.Hfss(
    project=project_path,
    version=AEDT_VERSION,
    non_graphical=NG_MODE,
    new_desktop=True,
)
hfss.change_material_override(True)

# ## Configure the electromagnetic analysis
#
# Limit adaptive mesh refinement to three passes to keep the example manageable.
# Disable the original broad sweep and add a separate sweep with nine points
# from 4.30 to 4.38 GHz, matching the Circuit sweep. A discrete sweep solves each of these nine
# frequencies rather than interpolating between a solver-selected set of points.
# Three passes may not satisfy the convergence target, so check the convergence report and increase
# the limit for an engineering study.

hfss_setup = hfss.setups[0]
hfss_setup.props["MaximumPasses"] = MAX_ADAPTIVE_PASSES
hfss_setup.props["Frequency"] = f"{SWEEP_STOP_GHZ}GHz"
original_sweep = hfss_setup.sweeps[0]
original_sweep.props["IsEnabled"] = False
if not original_sweep.update():
    raise RuntimeError("Could not disable the original HFSS frequency sweep.")
hfss_sweep = hfss_setup.add_sweep(
    name="CircuitSweep",
    sweep_type="Discrete",
    RangeType="LinearCount",
    RangeStart=f"{SWEEP_START_GHZ}GHz",
    RangeEnd=f"{SWEEP_STOP_GHZ}GHz",
    RangeCount=SWEEP_POINTS,
)
hfss_sweep.props["SaveRadFields"] = False
hfss_sweep.update()
if not hfss_sweep:
    raise RuntimeError("Could not create the HFSS frequency sweep.")

# ## Connect the via to a circuit
#
# The dynamic link uses the HFSS S-parameter solution to represent the transition
# in Circuit. Assign interface ports by terminal name rather than relying on the
# order in which the component pins are returned.

circuit = ansys.aedt.core.Circuit(project=hfss.project_name, version=AEDT_VERSION)
hfss_component = circuit.modeler.schematic.add_subcircuit_dynamic_link(pyaedt_app=hfss)
if not hfss_component:
    raise RuntimeError("Could not create the Circuit-HFSS dynamic link.")
circuit.modeler.schematic.refresh_dynamic_link(name=hfss_component.composed_name)
circuit.modeler.schematic.set_sim_option_on_hfss_subcircuit(component=hfss_component)
hfss_solution = f"{hfss_setup.name} : {hfss_sweep.name}"
circuit.modeler.schematic.set_sim_solution_on_hfss_subcircuit(
    component=hfss_component.composed_name, solution_name=hfss_solution
)

terminal_names = {
    "WavePortIN1_T1": "Input_1",
    "WavePortIN1_T2": "Input_2",
    "WavePortOUT5_T1": "Output_1",
    "WavePortOUT5_T2": "Output_2",
}
pins = {pin.name: pin for pin in hfss_component.pins}
if set(pins) != set(terminal_names):
    raise RuntimeError(f"Unexpected via terminals: {list(pins)}")

for terminal, port in terminal_names.items():
    if not circuit.modeler.schematic.create_interface_port(name=port, location=pins[terminal].location):
        raise RuntimeError(f"Could not create the Circuit port for {terminal}.")

# Drive only the first input terminal. The other three interface ports retain
# their reference terminations. The voltage is the source's AC magnitude, not
# the voltage necessarily delivered to the via.

source = circuit.assign_voltage_sinusoidal_excitation_to_ports(["Input_1"])
if not source:
    raise RuntimeError("Could not assign the Circuit input source.")
source.ac_magnitude = INPUT_VOLTAGE
source.ac_phase = INPUT_PHASE

# The diagram summarizes the excitation and terminations. The incident signal
# can be transmitted, reflected, coupled to another terminal, or dissipated in
# the transition. The arrows are conceptual; the S-parameters determine the
# actual response.
#
# <img src="_static/via_circuit_signal_flow.svg" alt="Single-ended circuit excitation and signal paths through the four-terminal via model" width="900">

# ## Solve the electrical operating point
#
# Solve the linked circuit and push its port excitations back to HFSS. This
# scales the electromagnetic fields used for the loss transfer. The Circuit
# sweep ends at the HFSS adaptive frequency, where field data are available.

setup_name = "ViaCircuit"
setup = circuit.create_setup(name=setup_name)
setup.props["SweepDefinition"]["Data"] = f"LINC {SWEEP_START_GHZ}GHz {SWEEP_STOP_GHZ}GHz {SWEEP_POINTS}"
if not circuit.analyze(cores=NUM_CORES):
    raise RuntimeError("Circuit analysis failed.")
circuit.save_project()
if not circuit.push_excitations(instance=hfss_component.refdes, setup=setup_name):
    raise RuntimeError("Could not push Circuit excitations to HFSS.")

# ## Transfer losses and solve the temperature
#
# Copy the model to Mechanical and map the HFSS losses at 4.38 GHz. Apply
# convection to the opposing y-normal faces of the five dielectric layers.
# This represents a simplified thermal environment rather than a complete board.

mech = ansys.aedt.core.Mechanical(project=hfss.project_name, version=AEDT_VERSION)
mech.copy_solid_bodies_from(design=hfss)
mech.change_material_override(True)
em_losses = mech.assign_em_losses(
    design=hfss.design_name,
    setup=hfss_setup.name,
    sweep="LastAdaptive",
    map_frequency=hfss_setup.props["Frequency"],
    surface_objects=hfss.get_all_conductors_names(),
)
if not em_losses:
    raise RuntimeError("Could not map HFSS losses to Mechanical.")
for layer in ["1_pd", "2_pd", "3_pd", "4_pd", "5_pd"]:
    convection = mech.assign_uniform_convection(
        assignment=[mech.modeler[layer].top_face_y, mech.modeler[layer].bottom_face_y],
        convection_value=CONVECTION_COEFFICIENT,
        temperature=AMBIENT_TEMPERATURE,
    )
    if not convection:
        raise RuntimeError(f"Could not assign convection to {layer}.")

mech.create_setup()
mech.save_project()
if not mech.analyze(cores=NUM_CORES):
    raise RuntimeError("Mechanical thermal analysis failed.")

# ## Inspect the via temperatures
#
# Plot temperature on the conductors and extract the maximum temperature in
# each via. Compare the two vias for this source and boundary condition; a
# different source, board assembly, or convection coefficient changes the result.
# The field values use the project's Celsius temperature unit.

surfaces = []
for conductor in mech.get_all_conductors_names():
    surfaces.extend(mech.modeler.get_object_faces(conductor))
temperature_plot = mech.post.create_fieldplot_surface(assignment=surfaces, quantity="Temperature")
temperature_image = temperature_plot.export_image(
    full_path=str(Path(temp_folder.name) / "via_temperature.png"),
    show_region=False,
    show_grid=False,
)
Image(filename=temperature_image)

for via in ["Via1", "Via2"]:
    maximum_temperature = mech.post.get_scalar_field_value(
        quantity="Temperature", scalar_function="Maximum", object_name=via
    )
    print(f"{via} maximum temperature: {maximum_temperature:.3f} °C")

# ## Save and clean up
#
# Copy the project from ``temp_folder.name`` before running the final cleanup
# cell if you want to keep the model and results.

mech.save_project()
mech.release_desktop()
time.sleep(3)
temp_folder.cleanup()
