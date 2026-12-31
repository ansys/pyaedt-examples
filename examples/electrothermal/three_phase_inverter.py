# # Estimating DC-link busbar heating in a three-phase inverter
#
# A traction inverter's DC-link busbars carry currents from the DC supply, capacitor
# banks, and switching modules. Their losses contribute to heating and can influence
# conductor sizing, cooling, and the temperature of nearby components.
#
# **Engineering question:** Where do the inverter's PWM currents produce losses in
# the DC-link busbars, and how can those losses be transferred to a thermal model?
#
# This example links a Q3D model of the busbars to a Twin Builder inverter circuit,
# extracts the terminal current spectrum, and uses the complex harmonics to define
# losses in Q3D. It then prepares an Icepak thermal model. The optional Icepak solve
# estimates the temperature for the simplified boundary conditions described below.
#
# ## Inverter and busbar background
#
# A three-phase inverter converts a DC supply into three controlled AC phase
# voltages, for example to drive an electric motor. It uses three half-bridges,
# each with switches that connect a phase to the positive or negative DC rail.
# Pulse-width modulation (PWM) controls the switching to produce the desired
# phase voltages and currents.
#
# A busbar is a conductive interconnect, commonly made from copper or aluminum,
# that distributes current between components. In this example, the positive and
# negative DC-link busbars connect the supply, three capacitor banks, and the
# three half-bridge modules. They are the **DC rails**, not the three motor-phase
# conductors. The model image below shows how these parts are arranged.
#
# Although the supply is DC, the switches draw time-varying currents from the
# rails. The DC-link capacitors supply and absorb part of the switching ripple
# locally. These currents cause resistive heating in the busbars, at higher
# frequencies, current crowding from skin and proximity effects can change where
# the losses occur. Busbar geometry and spacing also affect inductance and
# switching voltage transients.
#
# ## Why power-loss estimation is challenging?
#
# Accurate estimation of power-loss density in passive interconnects such as DC-link bus bars
# is challenging because multiple terminals can share the same conduction path, PWM currents
# introduce rich harmonic content, and terminal currents can be phase-shifted.
#
# Under these conditions, it is difficult to define equivalent DC currents that both reproduce
# the actual losses and satisfy current balance according to Kirchhoff's current law.
#
# Two common solutions are:
#
# - **Time-domain workflow** using the Maxwell A-Phi solver.
# - **Frequency-domain workflow** using Q3D Extractor (or SIwave for PCBs) for harmonic-loss calculation.
#
# This frequency-domain workflow preserves the magnitude and phase of each terminal
# current. The Q3D model accounts for the shared conduction paths and the frequency
# dependence of the extracted busbar parameters.
#
# ## Harmonic loss calculation workflow
#
# <img src="_static/3_phase_inverter/workflow.png" alt="" width="800">
#
# Keywords: **Twinbuilder**, **Q3D**, **Icepak**, **Electrothermal**.

# ## Perform imports and define constants
#
# Perform required imports.

import re
import tempfile
import time
from pathlib import Path

import ansys.aedt.core
import pandas as pd
from ansys.aedt.core import get_pyaedt_app
from ansys.aedt.core.examples.downloads import download_file
from IPython.display import Image

# ## Define constants
#
# Constants help ensure consistency and avoid repetition throughout the example.

AEDT_VERSION = "2027.1"
NUM_CORES = 4
NG_MODE = False  # Open AEDT UI when it is launched.
MAX_Q3D_PASSES = 1
TB_DESIGN_NAME = "3ph_circuit"
Q3D_DESIGN_NAME = "q3d_3ph"
ICEPAK_DESIGN_NAME = "Icepak_1"
# Set to True to solve the thermal model and display its results. The default
# skips this additional solve; it does not calculate the busbar temperature.
SOLVE_ICEPAK = False

# ## Create temporary directory
#
# Create a temporary working directory.
# The name of the working folder is stored in ``temp_folder.name``.
#
# > **Note:** The final cell in the notebook cleans up the temporary folder. If you want to
# > retrieve the AEDT project and data, do so before executing the final cell in the notebook.

temp_folder = tempfile.TemporaryDirectory(suffix=".ansys")

# ## Download AEDT file
#
# Set the local temporary folder to export the AEDT file to.

project_path = download_file(
    source="q3d_dynamic_link",
    name="busbar_q3d_tb.aedt",
    local_path=temp_folder.name,
)

# ## Launch Twinbuilder AEDT
#
# Create an instance of the ``Twinbuilder`` class.
# The Ansys Electronics Desktop will be launched with the active Twinbuilder design.
# The ``tb`` object is subsequently used to create and simulate the model.

tb = ansys.aedt.core.TwinBuilder(
    project=project_path,
    design=TB_DESIGN_NAME,
    version=AEDT_VERSION,
    non_graphical=NG_MODE,
    new_desktop=True,
)

# ## Configure the busbar extraction
#
# The supplied Q3D project allows up to 20 adaptive passes for DC conduction and
# AC extraction. Limit both to one for this example. The original extraction
# frequency and sweep remain unchanged, as does the circuit's 30 ms transient:
# the later FFT uses the 20–30 ms window.
#
# This reduced pass limit is a runtime-oriented approximation, not a convergence
# guarantee. For design decisions, increase the limit and compare the extracted
# quantities, losses, and temperatures until they are sufficiently stable.

q3d = get_pyaedt_app(tb.project_name, Q3D_DESIGN_NAME)
q3d_setup = q3d.setups[0]
q3d_setup.props["DC"]["Cond"]["MinPass"] = 1
q3d_setup.props["DC"]["Cond"]["MaxPass"] = MAX_Q3D_PASSES
q3d_setup.props["AC"]["MinPass"] = 1
q3d_setup.props["AC"]["MaxPass"] = MAX_Q3D_PASSES
if not q3d_setup.update():
    raise RuntimeError("Could not update the Q3D adaptive-pass limits.")
tb.set_active_design(TB_DESIGN_NAME)

# ## Model representation
#
# ### DC Link Busbars of a Three-phase PWM Inverter
#
# - Two busbars for DC link: DC plus and DC minus
# - 7 terminals per busbar: DC input, 3 terminals for capacitor banks,
# 3 terminals for the connection to 3 half-bridge power modules
#
# <img src="_static/3_phase_inverter/3_ph_pwm_inverter.png" alt="" width="500">
#
# ### PWM currents with rich harmonic content:
#
# <img src="_static/3_phase_inverter/harmonic_loss_content.png" alt="" width="600">
#
# ## Add Q3D component to Twinbuilder schematic
#
# Add a Q3D dynamic link to the Twinbuilder schematic.
# The Q3D State Space component creates a state-space model that is valid over a range of frequencies.
# The component uses RLGC model extracted from the Q3D design to create a frequency sweep.

comp = tb.add_q3d_dynamic_component(
    source_project=tb.project_name,
    source_design_name=Q3D_DESIGN_NAME,
    setup="Setup1",
    sweep="Sweep1",
    coupling_matrix_name="Original",
    state_space_dynamic_link_type="RLGC"
)
tb.set_active_design(TB_DESIGN_NAME)

# ## Place component on schematic
#
# Place the dynamic component on the schematic at the desired location (expressed in mm).
# Add page ports and ammeters to each terminal of the component.

x_position = 0.05
y_position = 0.05
comp.location = [x_position, y_position]
ammeter_x_factor = 0
previous_value = 0
reset = False
for pin in comp.pins:
    current_value = pin.angle
    if current_value != previous_value:
        if not reset:
            ammeter_x_factor = 0
            reset = True
        angle_page_port = 180
        angle_ammeter = 270
        ammeter_x_factor += 0.015
        label_position = "Right"
        ammeter_y_factor = -0.002
    else:
        angle_page_port = 0
        angle_ammeter = 90
        ammeter_x_factor -= 0.015
        label_position = "Left"
        ammeter_y_factor = 0.002

    prefix_1 = "dc_plus"
    prefix_2 = "dc_minus"
    prefix = prefix_1 if pin.name.startswith(prefix_1) else prefix_2
    terminal = pin.name.split(prefix, 1)[1].lstrip("_")
    ammeter = tb.modeler.schematic.create_component(
        name=terminal,
        component_library="Basic Elements\\Measurement\\Electrical",
        component_name="AM",
        location=[pin.location[0] + ammeter_x_factor, pin.location[1] - ammeter_y_factor],
        angle=angle_ammeter,
    )
    comp_page_port = tb.modeler.schematic.create_page_port(name=terminal,
                                                           location=ammeter.pins[0].location,
                                                           label_position=label_position,
                                                           angle=angle_page_port)
    tb.modeler.schematic.create_wire([ammeter.pins[1].location, pin.location])

# ## Solve transient setup
#
# Solve the transient setup.

solve_start = time.perf_counter()
if not tb.analyze_setup("TR", cores=NUM_CORES):
    raise RuntimeError("Twin Builder transient or linked Q3D analysis failed.")
print(f"Linked Q3D and Twin Builder analysis: {(time.perf_counter() - solve_start) / 60:.1f} min")

# ## Twinbuilder Post-processing : Time domain
#
# Create reports for capacitor currents, load currents, DC current and voltage.

cap_currents = tb.post.create_report(
    expressions=["Ca.I", "Cb.I", "Cc.I"],
    primary_sweep_variable="Time",
    plot_name="Capacitor Currents",
)

# add markers at 10ms and 20ms

cap_currents.add_cartesian_x_marker("10ms")
cap_currents.add_cartesian_x_marker("20ms")

# Plot only between 10ms and 20ms

cap_currents_range = tb.post.create_report(
    expressions=["Ca.I", "Cb.I", "Cc.I"],
    primary_sweep_variable="Time",
    plot_name="Capacitor Currents - [10ms-20ms]",
)
cap_currents_range.edit_x_axis_scaling(min_scale="10ms", max_scale="20ms")

i_load = tb.post.create_report(
    expressions=["L4.I", "L5.I", "L6.I"],
    primary_sweep_variable="Time",
    plot_name="Load Currents",
)
i_dc = tb.post.create_report(
    expressions=["dc_ground.I"],
    primary_sweep_variable="Time",
    plot_name="Idc",
)
v_dc = tb.post.create_report(
    expressions=["Vdc_minus.V", "Vdc_plus.V"],
    primary_sweep_variable="Time",
    plot_name="Vdc",
)

# ## Twinbuilder Post-processing : Frequency domain
#
# Create spectral reports for all sources in the whole spectral domain.
# Get the list of sources from the Q3D design.
# Then, create a spectral report in Twinbuilder for the real and imaginary parts of the source currents.

q3d = get_pyaedt_app(tb.project_name, Q3D_DESIGN_NAME)
sources = [source.name for source in q3d.boundaries_by_type["Source"]]
if not sources:
    raise RuntimeError("The Q3D design has no sources for the current spectrum.")
tb = get_pyaedt_app(tb.project_name, TB_DESIGN_NAME)

expressions = []
for source in sources:
    expressions.append(f"re({source}.I)")
    expressions.append(f"im({source}.I)")

# Create the spectral report for real and imaginary parts of source currents

new_report = tb.post.reports_by_category.spectral(expressions, "TR")
new_report.algorithm = "FFT"
new_report.window = "Rectangular"
new_report.max_frequency = "100kHz"
new_report.time_start = "20ms"
new_report.time_stop = "30ms"
new_report.variations = {"Spectrum": "All"}
new_report.create("Q3D_sources")
new_report.edit_x_axis_scaling(units="Hz")

# Export report in a CSV file

report_path = tb.post.export_report_to_csv(temp_folder.name, "Q3D_sources")

# ## Filter data
#
# Discard a frequency only when every source has both its real and imaginary
# current components below 0.01 A. This reduces the data passed to Q3D while
# retaining the same frequency points for every terminal. This current threshold
# does not bound the omitted loss; repeat with a lower threshold to check its effect.

q3d_sources_unfiltered = pd.read_csv(report_path, sep=",")
threshold = 0.01

# Preserve the frequency unit from the exported spectrum when defining the
# frequencies for Icepak's harmonic-loss mapping.

df = q3d_sources_unfiltered.copy()
freq_column = df.columns[0]
frequency_unit_match = re.search(r"\[([A-Za-z0-9_]+)\]", freq_column)
if not frequency_unit_match:
    raise ValueError(f"Missing frequency unit in spectrum column {freq_column!r}.")
frequency_unit = frequency_unit_match.group(1)
df[freq_column] = pd.to_numeric(df[freq_column], errors="raise")
src_masks = []
for source in sources:
    col_re = f"re({source}.I) [A]"
    col_im = f"im({source}.I) [A]"
    df[col_re] = pd.to_numeric(df[col_re], errors="raise")
    df[col_im] = pd.to_numeric(df[col_im], errors="raise")
    re_vals = df[col_re].abs()
    im_vals = df[col_im].abs()
    src_masks.append((re_vals < threshold) & (im_vals < threshold))
if df.isna().any().any():
    raise ValueError("The exported current spectrum contains missing values.")

# A row is removed only if every source mask is True for that row
rows_all_small = pd.concat(src_masks, axis=1).all(axis=1) if src_masks else pd.Series(False, index=df.index)
q3d_sources_filtered = df[~rows_all_small]
if q3d_sources_filtered.empty:
    raise RuntimeError("No current harmonics remain after filtering.")

print(f"Retained {len(q3d_sources_filtered)} of {len(q3d_sources_unfiltered)} frequency points.")

# The table identifies the strongest retained terminal-current components. It
# is not a loss ranking: loss also depends on the busbar resistance matrix and
# the relative phases of all terminal currents.

harmonic_magnitudes = pd.DataFrame(
    {
        source: (
            q3d_sources_filtered[f"re({source}.I) [A]"] ** 2
            + q3d_sources_filtered[f"im({source}.I) [A]"] ** 2
        ) ** 0.5
        for source in sources
    }
)
harmonic_summary = pd.DataFrame(
    {
        freq_column: q3d_sources_filtered[freq_column],
        "Largest terminal current [A]": harmonic_magnitudes.max(axis=1),
        "Terminal": harmonic_magnitudes.idxmax(axis=1),
    }
)
harmonic_summary.nlargest(10, "Largest terminal current [A]")

# Save filtered data back to a new CSV file

q3d_sources_filtered_path = Path(tb.working_directory) / "Q3D_sources_filtered.csv"
q3d_sources_filtered.to_csv(q3d_sources_filtered_path, sep=",", index=False)

# Save real and imaginary part in separate tab-separated files
# Each .tab file will contain two columns: frequency and the corresponding part (real or imaginary)
# After exporting, import each .tab file as a dataset 1D in Q3D

harmonic_loss = {}
for source in sources:
    dataset_names = []
    for component in ("re", "im"):
        col = f"{component}({source}.I) [A]"
        new_file_name = Path(tb.working_directory) / f"{col}.tab"
        q3d_sources_filtered[[freq_column, col]].to_csv(new_file_name, sep="\t", index=False)
        dataset_name = f"{component}_{source}"
        if not q3d.import_dataset1d(str(new_file_name), name=dataset_name, is_project_dataset=False):
            raise RuntimeError(f"Could not import the current dataset {dataset_name}.")
        dataset_names.append(dataset_name)
    harmonic_loss[source] = tuple(dataset_names)

# ## Q3D: Harmonic loss setup
#
# Specify real and imaginary currents for each source to compute harmonic loss.

if not q3d.edit_sources(harmonic_loss=harmonic_loss):
    raise RuntimeError("Could not assign the harmonic-current datasets to Q3D sources.")

# ## Q3D Post-processing
#
# Plot the harmonic loss density on the surface of the objects

plot = q3d.post.create_fieldplot_surface(["dc_terminal", "dc_terminal_1_2"],
                                         "Harmonic_Loss_Density",
                                         intrinsics={"Freq": "0.5GHz", "Phase": "0deg"})
q3d.save_project()

fs = plot.folder_settings
fs.scale_settings.scale_type = "MinMax"
fs.update()
fs.scale_settings.scale_settings.max_value = 1040000
fs.scale_settings.scale_settings.min_value = 0.1
fs.scale_settings.log = True
fs.update()

# Display the loss-density map generated for this run. The field plot uses the
# 500 MHz adaptive field solution; the harmonic-current datasets represent the
# terminal spectrum through 100 kHz. The map is a visualization of the
# harmonic-loss calculation, not a temperature result.

loss_image = plot.export_image(full_path=str(Path(temp_folder.name) / "harmonic_loss.png"), show_grid=False)
Image(filename=loss_image)

# ## Create Icepak Design
#
# Create an Icepak to run a thermal simulation

ipk = ansys.aedt.core.Icepak(version=AEDT_VERSION, design=ICEPAK_DESIGN_NAME)

# ## Busbar model in Icepak
#
# - In the thermal simulation, the busbars are usually integrated in a larger CAD assembly
# - In this example, the focus is on the electrothermal workflow, and a simplified thermal model is used
#
# <img src="_static/3_phase_inverter/busbar_thermal.png" alt="" width="500">
#
# EM loss setup with Harmonic Loss option enabled:
#
# <img src="_static/3_phase_inverter/em_loss_setup.png" alt="" width="400">
#
# ## Copy bodies from Q3D to Icepak
#
# Copy solid bodies from Q3D design to Icepak design

copy_bodies_from_q3d = q3d.modeler.get_objects_by_material("copper") + q3d.modeler.sheet_objects
ipk.copy_solid_bodies_from(q3d, assignment=copy_bodies_from_q3d, include_sheets=True)

# ## Change region padding and create subregion
#
# Change region padding and create subregion to enclose the objects imported from Q3D

padding = ["Percentage Offset", "Percentage Offset", "Percentage Offset", "Percentage Offset",
           "Absolute Offset", "Absolute Offset"]
ipk.modeler.change_region_padding(
    padding_data=[100, 100, 50, 50, "200mm", "200mm"],
    padding_type=padding
)
ipk.modeler.get_objects_by_material("air")[0].is_model = False
subregion = ipk.modeler.create_subregion(padding_values=[10, 10, 10, 10, 50, 50],
                                         padding_types="Percentage Offset",
                                         assignment=["dc_terminal", "dc_terminal_1_2"],
                                         name="Subregion")

# ## Assign EM losses
#
# Assign EM losses from Q3D to the objects imported in Icepak.
# Set the harmonic loss values computed in Q3D as intrinsic values for the EM loss boundary condition.

variables_mapping = {}
for key, value in q3d.variable_manager.design_variables.items():
    variables_mapping[key] = value.expression

ipk.assign_em_losses(
    design=Q3D_DESIGN_NAME,
    setup="Setup1",
    sweep="LastAdaptive",
    parameters=variables_mapping,
    assignment=["dc_terminal", "dc_terminal_1_2"],
)

result = [f"{frequency}{frequency_unit}" for frequency in q3d_sources_filtered[freq_column]]

EM_loss = ipk.boundaries_by_type["EMLoss"][0]
EM_loss.auto_update = False
EM_loss.props["ForceSourceToSolve"] = False
EM_loss.props["PreservePartnerSoln"] = False
EM_loss.props["Intrinsics"] = ["500MHz"]
EM_loss.props["Q3DEMLossType"] = "HarmonicLoss"
EM_loss.props["IntrinsicsHarmonicLoss"] = result
EM_loss.props["HarmonicLossSweepCoupling"] = False
EM_loss.update()

# ## Assign stationary wall boundary condition
#
# Assign stationary wall boundary condition with temperature to the sources

ipk.assign_stationary_wall_with_temperature(
    geometry=["module_a_minus", "module_a_plus", "module_b_minus", "module_b_plus", "module_c_minus", "module_c_plus"],
    name="stationary_wall",
    temperature=80,
    thickness="10mm",
    material="Al-Extruded",
    radiate=False,
    radiate_surf_mat="Steel-oxidised-surface",
    shell_conduction=True,
)

# ## Icepak setup
#
# Set "Temperature" as the only problem type in the Icepak setup

setup = ipk.create_setup()
setup.props["Include Flow"] = False

# ## Analysis
#
# The optional solve uses the mapped harmonic losses and a simplified,
# temperature-only thermal model. Six module contacts are held at 80 °C through
# the specified stationary-wall boundaries. This is not a complete inverter
# cooling model. When the flag is false, no temperature is calculated.

if SOLVE_ICEPAK:
    thermal_start = time.perf_counter()
    if not ipk.analyze_setup(ipk.setups[0].name, cores=NUM_CORES):
        raise RuntimeError("Icepak thermal analysis failed.")
    print(f"Icepak thermal analysis: {(time.perf_counter() - thermal_start) / 60:.1f} min")

# ## Icepak Post-processing
#
# Post-processing: plot temperature distribution and volumetric heat loss on the surface of the objects

if SOLVE_ICEPAK:
    temp = ipk.post.create_fieldplot_surface(assignment=["dc_terminal", "dc_terminal_1_2"], quantity="Temperature", plot_name="Temperature")
    vol_heat_loss = ipk.post.create_fieldplot_volume(assignment=["dc_terminal", "dc_terminal_1_2"], quantity="VolumeHeatLoss", plot_name="VolumeHeatLoss")

# ## Interpret the results
#
# Current harmonics alone do not identify the hottest location: the spatial
# loss distribution also depends on the busbar geometry and on how the currents
# combine. When the Icepak solve is enabled, inspect the predicted temperature
# distribution and compare its peak with the relevant conductor, insulation,
# and component limits.
#
# The following maps illustrate the intended results; they are not generated
# by this run. Verify mesh convergence, retained harmonics, material properties,
# and thermal boundaries before using the results for a design decision.
#
# <img src="_static/3_phase_inverter/loss_temp_map.png" alt="" width="700">
#
# ## Release AEDT

ipk.save_project()
ipk.release_desktop()

# Wait 3 seconds to allow AEDT to shut down before cleaning the temporary directory.
time.sleep(3)

# ## Clean up
#
# All project files are saved in the folder ``temp_folder.name``.
# If you've run this example as a Jupyter notebook, you
# can retrieve those project files. The following cell
# removes all temporary files, including the project folder.

temp_folder.cleanup()
