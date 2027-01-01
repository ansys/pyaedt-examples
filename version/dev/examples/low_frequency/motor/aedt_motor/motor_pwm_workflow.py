# # PWM Losses Calculation in a Permanent Magnet Machine
#
# This example covers the workflow to compute the PWM losses in an IPM motor, using the Maxwell 2D model and the SVPWM
# feature to automatically generate the voltage waveform for each operating point.
#
# A set of operating points is defined containing the information of the stator current peak and phase advance for each
# torque/speed combination selected for the PWM analysis.
#
# The purpose of this workflow is producing the machine loss maps considering the PWM voltage supply. The set of points
# to simulate is selected by the user and requires to define the operating points with speed and current
# (amplitude and phase). The parametric analysis is carried out using the Maxwell Optimetrics feature to enable parallel
# simulations.
#
# The procedure is divided into the following steps:
#
# - **Define the operating points**. The operating points have to be defined in the proper table later in the procedure,
# specifying the stator current amplitude, phase advance and speed.
#
# - **Current-Driven Simulations**. Every operating point selected for PWM analysis is first analyzed with a current
# driven simulation. The stator current (amplitude and phase advance) and speed are imposed to derive the voltage
# required to apply the reference current. The current driven simulation post-processing is carried out to compute the
# first harmonic of the voltage, which will be the reference voltage to create the PWM waveform.
#
#   - The current driven simulation is carried out and the d- and q-axis flux linkage ($\Lambda_{\text{d,2D}}$ and $\Lambda_{\text{q,2D}}$)
#   is derived as well as the average
#   value. Knowing the stator resistance ($R_{\text{s}}$) and end-winding inductance ($L_{\text{ew}}$),
#   the stator voltage ($V_{\text{d}}$, $V_{\text{q}}$) is computed (see the picture below).
#   - The voltage ($V_{\text{d}}$, $V_{\text{q}}$) is elaborated (computation of $V_{\text{peak}}$ and $\varphi_{\text{V}}$)
#   to get the reference voltage for the PWM simulation,
#   using the expression: $v_{\text{ref}}(t) = V_{\text{peak}} \sin \left(\Omega_{\text{s}}t - \varphi_{\text{V}} + \dfrac{\pi}{2}\right)$.
#
# <img src="_static/motor_pwm_workflow/CurrentDrivenPost.png" alt="" width="600">
#
# - **PWM Simulations**. The current driven analysis, carried out in the previous step, derives the amplitude and phase
# of the voltage first harmonic required in each operating point. The voltage definition is used to generate the PWM
# voltage. This approach is intended to reduce as much as possible the electrical transient during the PWM voltage
# driven simulation. The simulations are repeated in each operating point, supplying the machine with the PWM and
# extracting the machine losses.
#
#   - In the first figure, the PWM voltage is compared to the reference.
#   - In the second figure, the current in the PWM voltage driven simulation is compared to sinusoidal current.
#   The PWM current does not show a significant transient behavior, meaning that the voltage applied and the
#   initialization current are consistent and well setup.
#   - In the third the torque from the PWM voltage simulation and the sinusoidal current simulation are compared.
#
# <img src="_static/motor_pwm_workflow/PWMPost.png" alt="" width="900">
#
#

# Keywords: **Maxwell 2D**, **transient**, **motor**

# ## Prerequisites
#
# ### Perform imports

# +

import os
import tempfile
import time

import ansys.aedt.core
import numpy as np
from ansys.aedt.core.examples.downloads import download_file
from ansys.aedt.core.generic.numbers_utils import Quantity
from ansys.aedt.core.generic.file_utils import write_csv

# -

# ### Define Constants

# #### AEDT constants

# Specify the AEDT version to use. For the PWM feature, version 2026.1 and following are recommended:

AEDT_VERSION = "2027.1"

# Specify the number of cores AEDT can use:

NUM_CORES = 4

# Specify the number of tasks, to define how many models (operating points) are simulated in parallel during the
# Optimetrics:

NUM_TASKS = NUM_CORES - 1

# Enable the non-graphic mode:

NG_MODE = False  # Open AEDT UI when it is launched.

# ### Create temporary directory and define filenames
#
# Create a temporary working directory.
# The name of the working folder is stored in ``temp_folder.name``.
#
# > **Note:** The final cell in the notebook cleans up the temporary folder. If you want to
# > retrieve the AEDT project and data, do so before executing the final cell in the notebook.

temp_folder = tempfile.TemporaryDirectory(suffix=".ansys")

# ## Model preparation
#
# ### Download the example project file
#
# Many PyAEDT examples use project files or data from the
# [Ansys example data repository](https://www.github.com/ansys/example-data)
# in GitHub.
#
# > *Note:* You can update ``settings`` as shown below
# > to work with a local copy of the
# > [example-data](https://github.com/ansys/example-data) repository.
# > Replace ``'/home/user/repo/example-data'`` with
# > the path to the cloned ``"example-data"`` repository.
#
# ``` python
# from ansys.aedt.core import settings
# settings.use_example_data = True
# settings.local_example_folder = r'/home/user/repo/example-data'
# ```

# Retrieve the example model and place
# it in the project folder.

aedt_file = download_file(
    source="maxwell_pwm_wf",
    name="model.aedt",
    local_path=temp_folder.name,
)

# #### Model constants

# Stator winding total resistance [Ohm]:

STATOR_RESISTANCE = 0.01958

# Stator winding 2D resistance [Ohm]:

STATOR_RESISTANCE_2D = 0.01237

# End-winding inductance [H]:

END_WINDING_INDUCTANCE = 1.868e-6

# Pole pairs:

POLE_PAIRS = 4

# #### Define constants for the current driven simulation
#
# The current driven simulation is carried out over 1 full electrical cycle. The outputs (torque, flux linkage) are
# computed over the last 1/6th of the period.

# Number of electric periods to simulate:

CD_PERIOD_MULTIPLIER = 1

# Points per electrical cycle:

CD_NUM_TORQUE_POINTS_PER_CYCLE = 30

# Starting point for performing the average on the resulting curves (number of electric periods). The average is
# computed from this point up to the end of the simulation (CD_PERIOD_MULTIPLIER):

CD_PERIOD_MULTIPLIER_START = 5 / 6

# Current driven optimetrics file name and path:

CD_OPTIMETRICS_CSV_FILENAME = "Optimetrics_CD"
CD_OPTIMETRICS_CSV_PATH = os.path.join(temp_folder.name, CD_OPTIMETRICS_CSV_FILENAME + ".csv")

# Current driven Maxwell model name:

CD_DESIGN_NAME = "Sinusoidal_Current"

# #### Define constants for the PWM voltage simulation
#
# The following constants determine both the PWM voltage definition and the simulation settings. The Maxwell tab to
# define the PWM voltage for the simulation is the following:

# <img src="_static/motor_pwm_workflow/PWM_UI_Maxwell.png" alt="" width="400">

# The winding definition must be done using the PWM option:

# <img src="_static/motor_pwm_workflow/winding_setting.png" alt="" width="600">

# - "BusDC" = PWM_BUS_DC_VOLTAGE * PWM_BUS_DC_MULTIPLIER.
# - "PhaseVoltagePeak" is the amplitude of the fundamental voltage to generate. Changed for each operating point as a
# variable in the Optimetrics.
# - "PhaseVoltageAngle" is the phase of the reference voltage. Changed for each operating point as a  variable in the
# Optimetrics.
# - The reference voltage equation is: $v_{\text{ref}}(t) = V_{\text{peak}} \sin \left(\Omega_{\text{s}}t - \phi_{\text{V}}\right)$
# - "StatorFrequency" is changed for each operating point as a variable in the Optimetrics.
# - SwitchingFrequency = PWM_SWITCHING_FREQUENCY
# - Tmin = PWM_TMIN is the minimum time step used to sample the PWM voltage. The software automatically applies it in
# proximity of the switching event to have high points density around the voltage variation. In this example, it  is
# defined as 1/20th of the switching period. This value can be properly reduced to obtain a better sampling of the PWM
# voltage. The authors suggest to modify the value to 1/100.
# - Tmax = PWM_TMAX is the maximum time step used to sample the PWM voltage. The software automatically applies it when
# the voltage is constant after the switching event. This variable time step approach allows to reduce the simulation
# time, still applying carefully the PWM voltage. In this example, the maximum time step is 3 times the minimum time
# step.
# - In the winding definition, the stator current is defined by the amplitude of the fundamental "IPeak" and the
# phase advance "PhaseAdvance".
# - "StatorResistance" is the winding DC resistance and "EndWindingInductance" is the end-winding analytical inductance.

# The properties above are already defined in the Maxwell file, model "PWM_Voltage" in Maxwell 2D --> Design Properties.
# As described below, some of the properties will be changed during the Optimetrics analyses.
#
# <img src="_static/motor_pwm_workflow/properties_1.png" alt="" width="600">

# Switching Frequency [Hz]:

PWM_SWITCHING_FREQUENCY = 10000

# Switching Period [s]:

PWM_SWITCHING_PERIOD = 1 / PWM_SWITCHING_FREQUENCY

# Ratio between maximum and minimum time step:

PWM_TMAX_TMIN_RATIO = 3

# Minimum time-step for PWM simulations:

PWM_TMIN = PWM_SWITCHING_PERIOD / 20

# Maximum time-step for PWM simulations:

PWM_TMAX = PWM_TMAX_TMIN_RATIO * PWM_TMIN

# Bus DC voltage and the multiplier to account the inverter voltage drop:

PWM_BUS_DC_VOLTAGE = 720
PWM_BUS_DC_MULTIPLIER = 0.97

# The PWM voltage driven simulation is carried out over 2 electric periods to allow all the losses and induced
# currents to converge. All the outputs (iron, copper and magnet losses) are averaged over the last period.

# Number of electric periods to simulate in the PWM simulation:

PWM_PERIOD_MULTIPLIER = 2

# Starting point of the time window to perform the average of the output quantities (number of electric periods). The
# average is computed from this point up to the end of the simulation (PWM_PERIOD_MULTIPLIER):

PWM_PERIOD_MULTIPLIER_START = 1

# PWM optimetrics file name and path:

PWM_OPTIMETRICS_CSV_FILENAME = "Optimetrics_PWM"
PWM_OPTIMETRICS_CSV_PATH = os.path.join(temp_folder.name, PWM_OPTIMETRICS_CSV_FILENAME + ".csv")

# PWM Maxwell model name:

PWM_DESIGN_NAME = "PWM_Voltage"

# PWM simulations results file path (change the path to the desired location, default is the temp folder):

OUTPUT_PWM_CSV_PATH = os.path.join(temp_folder.name, "PWM_losses.csv")

# #### Define common output variables for both current driven and PWM simulations
#
# - "ThetaED" is the dq reference frame position in electric degrees: $\vartheta_{\text{ED}} = \Omega_{s}t + \pi$
# - "PsiD" is the d-axis flux linkage: $\lambda_{\text{d}} = \dfrac{2}{3}\left(
# \lambda_{\text{A}}\cos\left(\vartheta_{\text{ED}}\right) +
# \lambda_{\text{B}}\cos\left(\vartheta_{\text{ED}}-\dfrac{2\pi}{3}\right) +
# \lambda_{\text{C}}\cos\left(\vartheta_{\text{ED}}-\dfrac{4\pi}{3}\right) \right)$
# - "PsiQ" is the d-axis flux linkage: $\lambda_{\text{q}} = -\dfrac{2}{3}\left(
# \lambda_{\text{A}}\sin\left(\vartheta_{\text{ED}}\right) +
# \lambda_{\text{B}}\sin\left(\vartheta_{\text{ED}}-\dfrac{2\pi}{3}\right) +
# \lambda_{\text{C}}\sin\left(\vartheta_{\text{ED}}-\dfrac{4\pi}{3}\right) \right)$
# - "TorqueDQ" is the torque calculated from the d- and q- axis current and flux linkage:
# $T_{\text{dq}} = \dfrac{3}{2}p\left(\lambda_{\text{d}}i_{\text{q}} - \lambda_{\text{q}}i_{\text{d}}\right)$,
# with $p$ the number of pole pairs.
# - "StatorHy" is the stator hysteresis losses. Every portion of the stator must be added in the definition
# - "StatorEddy" is the stator eddy current losses. Every portion of the stator must be added in the definition
# - "RotorEddy" is the rotor eddy current losses. Every portion of the rotor must be added in the definition
# - "MagLoss" is the magnet losses. Every magnet must be added in the definition.
# - "WindingLoss" is the solid winding losses.
#
# > **Note**: the electrical angle for the transformation ABC to dq, defined in the first output variable
# > $\vartheta_{\text{ED}} = \Omega_{s}t + \pi$, needs $\pi$ added, since the d-axis is aligned with the negative
# > phase-A magnetic axis.
# >
# > <img src="_static/motor_pwm_workflow/alignement.png" alt="" width="400">

output_vars = {
    "ThetaED": "((pi * MachineRPM/1rpm*NumPoles / 60*time)) + pi",
    "PsiD": "2/3*(FluxLinkage(WG_Ph1_P1)*cos(ThetaED)+FluxLinkage(WG_Ph2_P1)*cos(ThetaED - 120deg)+FluxLinkage(WG_Ph3_P1)*cos(ThetaED - 240deg))",
    "PsiQ": "2/3*(FluxLinkage(WG_Ph1_P1)*-sin(ThetaED)+FluxLinkage(WG_Ph2_P1)*-sin(ThetaED - 120deg)+FluxLinkage(WG_Ph3_P1)*-sin(ThetaED - 240deg))",
    "TorqueDQ": "3/2*NumPoles/2*(PsiD*Iq_peak - PsiQ*Id_peak)",
    "StatorHy": "HysteresisLoss(Stator_1) + HysteresisLoss(Stator_2)",
    "StatorEddy": "EddyCurrentLoss(Stator_1) + EddyCurrentLoss(Stator_2)",
    "RotorHy": "HysteresisLoss(Rotor_1) + HysteresisLoss(Rotor_2) + HysteresisLoss(Rotor_3)",
    "RotorEddy": "EddyCurrentLoss(Rotor_1) + EddyCurrentLoss(Rotor_2) + EddyCurrentLoss(Rotor_3)",
    "MagLoss": "SolidLoss(L1_1Magnet1N1_1) + SolidLoss(L1_1Magnet2N1_1) + SolidLoss(L2_1Magnet1N1_1) + SolidLoss(L2_1Magnet2N1_1)",
    "WindingLoss": "PerWindingSolidLoss(WG_Ph1_P1) + PerWindingSolidLoss(WG_Ph2_P1) + PerWindingSolidLoss(WG_Ph3_P1)",
}

# ## Define The Operating Points

# The operating points are defined in the following table. The rotor speed and stator current phase advance and
# amplitude must be defined. For this example, two operating points are considered.

OPERATING_POINTS = [
    ['MachineRPM', 'PhaseAdvance', 'IPeak'],
    ['15000', '79.41244351', '231.129587'],
    # ['15000', '75.66628551', '308.3753812'],
    # ['15000', '75.39984866', '411.7977408'],
    # ['15000', '77.59084809', '578.0743934'],
    ['15000', '78.96214049', '645.8155811']
]

# ## Run the Current Driven Optimetrics

# ### Write the csv file containing the operating points to define the current driven Optimetrics.

rows = OPERATING_POINTS[1:]  # skip header
speed_str_vec, phase_advance_str_vec, peak_current_str_vec = map(list, zip(*rows))

speed_str_vec_uom = [f"{x}rpm" for x in speed_str_vec]
phase_advance_str_vec_uom = [f"{x}deg" for x in phase_advance_str_vec]
peak_current_str_vec_uom = [f"{x}A" for x in peak_current_str_vec]

header_current_driven = OPERATING_POINTS[0]
operating_points_current_driven_uom = [header_current_driven] + [
    list(row) for row in zip(speed_str_vec_uom, phase_advance_str_vec_uom, peak_current_str_vec_uom)
]

n_op_points = len(operating_points_current_driven_uom) - 1  # exclude header

left_col = ['*'] + [str(i) for i in range(1, n_op_points + 1)]

optimetrics_current_driven_list = [
    [left_col[i]] + operating_points_current_driven_uom[i]
    for i in range(len(operating_points_current_driven_uom))
]
write_csv(CD_OPTIMETRICS_CSV_PATH, optimetrics_current_driven_list)

# The current driven optimetrics file created is the following:

# <img src="_static/motor_pwm_workflow/OptimetricsCD.png" alt="" width="400">

# ### Launch Maxwell 2D

# Launch AEDT and Maxwell 2D after first setting up the project, the version and the graphical mode:

m2d = ansys.aedt.core.Maxwell2d(
    project=aedt_file,
    version=AEDT_VERSION,
    design=CD_DESIGN_NAME,
    solution_type="TransientXY",
    new_desktop=True,
    non_graphical=NG_MODE,
)

# The current driven Optimetrics is carried out using the model "Sinusoidal_Current":

# <img src="_static/motor_pwm_workflow/model.png" alt="" width="750">

# ### Define the variables in the model

# Set the Maxwell variable the number of periods to simulate:

m2d["PeriodMultiplier"] = CD_PERIOD_MULTIPLIER

# Set the Maxwell Variable the number of points per cycle:

m2d["NumTorquePointsPerCycle"] = CD_NUM_TORQUE_POINTS_PER_CYCLE

# The following variables are defined with their expressions, since they will be changed at each iteration of the
# Optimetrics analysis.
# - The stator frequency is defined according to the machine speed, which changes at every iteration:
# $F_{\text{s}} = \dfrac{p}{2}\dfrac{n}{60}$, with $n$ the rotor speed in rpm.
# - The stop time is defined according to the stator current period $\dfrac{1}{F_{\text{s}}}$
# and the number of periods to simulate.
# - The time step for the current driven simulation depends on the number of points per cycle, specified above.

m2d.variable_manager["StatorFrequency"].expression = "NumPoles/2*MachineRPM/1rpm/60" + "*1Hz"
cd_stop_time_expr = "1/StatorFrequency*1Hz*1s*PeriodMultiplier"
cd_time_step_expr = "1/StatorFrequency*1Hz*1s/NumTorquePointsPerCycle"

# Below, the Design Properties relevant for the current driven Optimetrics, defined above. "MachineRPM",
# "IPeak", "PhaseAdvance" will be directly changed in the parametric analyis:

# <img src="_static/motor_pwm_workflow/properties_2.png" alt="" width="600">

# <img src="_static/motor_pwm_workflow/Winding_CD.png" alt="" width="600">

# ### Define the simulation setup

setup_name = "MySetupAuto"
setup = m2d.create_setup(name=setup_name)
setup.props["StopTime"] = str(cd_stop_time_expr)
setup.props["TimeStep"] = str(cd_time_step_expr)
setup.props["NonlinearSolverResidual"] = "0.00000001"
setup.props["OutputPerObjectCoreLoss"] = True
setup.props["OutputPerObjectSolidLoss"] = True
setup.update()

# <img src="_static/motor_pwm_workflow/Setup_CD.png" alt="" width="600">

# ### Define output variables

for k, v in output_vars.items():
    m2d.create_output_variable(k, v)

# Define the transformation from ABC to dq currents:
# - $i_{\text{d}} = \dfrac{2}{3}\left(
# i_{\text{A}}\cos\left(\vartheta_{\text{ED}}\right) +
# i_{\text{B}}\cos\left(\vartheta_{\text{ED}}-\dfrac{2\pi}{3}\right) +
# i_{\text{C}}\cos\left(\vartheta_{\text{ED}}-\dfrac{4\pi}{3}\right) \right)$
# - $i_{\text{q}} = -\dfrac{2}{3}\left(
# i_{\text{A}}\sin\left(\vartheta_{\text{ED}}\right) +
# i_{\text{B}}\sin\left(\vartheta_{\text{ED}}-\dfrac{2\pi}{3}\right) +
# i_{\text{C}}\sin\left(\vartheta_{\text{ED}}-\dfrac{4\pi}{3}\right) \right)$

# In the current driven simulation, use the command "InputCurrent" for the current driven simulation:

m2d.create_output_variable("Id_peak", "2/3*(InputCurrent(WG_Ph1_P1)*cos(ThetaED)+InputCurrent(WG_Ph2_P1)*cos(ThetaED - 120deg)+InputCurrent(WG_Ph3_P1)*cos(ThetaED - 240deg))")
m2d.create_output_variable("Iq_peak", "2/3*(InputCurrent(WG_Ph1_P1)*-sin(ThetaED)+InputCurrent(WG_Ph2_P1)*-sin(ThetaED - 120deg)+InputCurrent(WG_Ph3_P1)*-sin(ThetaED - 240deg))")

# ### Import the optimetrics csv setup file and run the Optimetrics analysis

# Import the csv file:

param_sweep = m2d.parametrics.add_from_file(CD_OPTIMETRICS_CSV_PATH, name=CD_OPTIMETRICS_CSV_FILENAME)

# The current driven Optimetrics is automatically setup in Maxwell:

# <img src="_static/motor_pwm_workflow/OptimetricsDC_Maxwell.png" alt="" width="400">

# Each operating point is defined by the variables "MachineRPM", "PhaseAdvance" and "IPeak", which will be changed in
# the Design Properties.

# Run the parametric analysis:
#
# - NUM_CORES is the number of cores to specify in the HPC options.
# - NUM_TASKS is the number of models analyzed in parallel during the Optimetrics.
# It has to be no more than NUM_CORES - 1, since one core will be the head of the process..

param_sweep.analyze(cores=NUM_CORES, tasks=NUM_TASKS, use_auto_settings=False)

# ## Execute the current driven optimetrics post-processing

# ### Load the simulation data and results

# Define the variations for the current driven Optimetrics variables "MachineRPM", "PhaseAdvance" and "IPeak". Set them
# all to "All" to read and store the results data related to veery operating point.

variations = {"MachineRPM": "All", "PhaseAdvance": "All", "IPeak": "All"}

# Load d-axis current data ("Id_peak" is a user defined output variable):

data_id = m2d.post.get_solution_data(
    expressions=["Id_peak"],
    setup_sweep_name=m2d.nominal_sweep,
    domain="Sweep",
    variations=variations,
    primary_sweep_variable="Time",
)

# Load q-axis current data ("Iq_peak" is a user defined output variable):

data_iq = m2d.post.get_solution_data(
    expressions=["Iq_peak"],
    setup_sweep_name=m2d.nominal_sweep,
    domain="Sweep",
    variations=variations,
    primary_sweep_variable="Time",
)

# Load d-axis flux linkage data ("PsiD" is a user defined output variable):

data_fd = m2d.post.get_solution_data(
    expressions=["PsiD"],
    setup_sweep_name=m2d.nominal_sweep,
    domain="Sweep",
    variations=variations,
    primary_sweep_variable="Time",
)

# Load q-axis flux linkage data ("PsiQ" is a user defined output variable):

data_fq = m2d.post.get_solution_data(
    expressions=["PsiQ"],
    setup_sweep_name=m2d.nominal_sweep,
    domain="Sweep",
    variations=variations,
    primary_sweep_variable="Time",
)

# Initialize id_vec, iq_vec, fd_vec, fq_vec:

id_vec = np.zeros(n_op_points)
iq_vec = np.zeros(n_op_points)
fd_vec = np.zeros(n_op_points)
fq_vec = np.zeros(n_op_points)

# ### For each operating point, perform the average in the selected time window and store the result

# - Load the d-axis current data active variation, according to the operating point.
# - Load the time array (x-axis) from data_id.
# - Determine the index of the start and end point of the time window to make the average of the output quantities
# on the last 1/6th of the electric period.
# - Retrieve the array of Id (y-axis) from data_id.
# - id_window is the portion of id_values belonging to the selected time window and id_mean is the average.
# - Perform the same operations on the q-axis current.
# - Perform the same operations on the d-axis flux linkage.
# - Perform the same operations on the q-axis flux linkage.
# - Store results in id_vec, iq_vec, fd_vec, fq_vec.

for op_idx in range(n_op_points):

    data_id.active_variation = data_id.variations[op_idx] # load selected operating point variation

    time_values = data_id.get_expression_data(formula="magnitude")[0]

    time_frame = time_values[-1] * CD_PERIOD_MULTIPLIER_START / CD_PERIOD_MULTIPLIER
    time_frame_index = np.abs(time_values - time_frame).argmin()  # index for the time frame

    id_values = data_id.get_expression_data(formula="real")[1] # retreive Id values array.

    id_window = id_values[time_frame_index:]
    id_mean = sum(id_window) / len(id_window)


    data_iq.active_variation = data_iq.variations[op_idx] # elaborate q-axis current data.
    iq_values = data_iq.get_expression_data(formula="real")[1]
    iq_window = iq_values[time_frame_index:]
    iq_mean = sum(iq_window) / len(iq_window)


    data_fd.active_variation = data_fd.variations[op_idx] # elaborate d-axis flux linkage data.
    fd_values = data_fd.get_expression_data(formula="real")[1]
    fd_window = fd_values[time_frame_index:]
    fd_mean = sum(fd_window) / len(fd_window)


    data_fq.active_variation = data_fq.variations[op_idx] # elaborate q-axis flux linkage data.
    fq_values = data_fq.get_expression_data(formula="real")[1]
    fq_window = fq_values[time_frame_index:]
    fq_mean = sum(fq_window) / len(fq_window)


    id_vec[op_idx] = id_mean
    iq_vec[op_idx] = iq_mean
    fd_vec[op_idx] = fd_mean
    fq_vec[op_idx] = fq_mean

# ### Compute the voltage first harmonic amplitude and phase

# The current definition used in this optimetrics, will be also used as the initialization current in the PWM voltage
# optimetrics. For this reason, the voltage amplitude and phase is important to be correctly derived to be consistent
# with the initialization current (and the motor alignment).

# Initialize the voltage amplitude and phase arrays:

voltage_peak_vec = np.zeros(n_op_points)
voltage_angle_vec = np.zeros(n_op_points)

# For each operating point, compute the voltage:

# - Retrieve the d- and q-axis current, d- and q-axis flux linkage and speed.
# - Determine the frequency and angular speed.
# - Determine voltage d- and q-axis components, using the equations:
#
#   $V_{\text{d}} = R_{\text{s}}I_{\text{d}} - \Omega_{\text{s}}\left(\Lambda_{\text{q,2D}} + L_{\text{ew}}I_{\text{q}}\right)$
#
#   $V_{\text{q}} = R_{\text{s}}I_{\text{d}} + \Omega_{\text{s}}\left(\Lambda_{\text{d,2D}} + L_{\text{ew}}I_{\text{d}}\right)$
#
# - Calculate the voltage fundamental amplitude and phase:
#
#   $V_{\text{peak}} = \sqrt{V_{\text{d}}^2 + V_{\text{q}}^2}; \,\,\,\, \varphi_{\text{V}} = -\arctan\left(\dfrac{V_{\text{q}}}{V_{\text{d}}}\right)$

for op_idx in range(n_op_points):

    isd = id_vec[op_idx] # average Id in the selected operating point
    isq = iq_vec[op_idx] # average Iq in the selected operating point
    fd = fd_vec[op_idx] # average Fd in the selected operating point
    fq = fq_vec[op_idx] # average Fq in the selected operating point
    speed = float(speed_str_vec[op_idx]) # speed in the selected operating point


    stator_frequency = POLE_PAIRS * speed / 60
    angular_speed = stator_frequency * 2 * np.pi


    vd = STATOR_RESISTANCE * isd - angular_speed * (fq + END_WINDING_INDUCTANCE * isq)
    vq = STATOR_RESISTANCE * isq + angular_speed * (fd + END_WINDING_INDUCTANCE * isd)


    voltage_peak_vec[op_idx] = np.hypot(vd, vq) # compute voltage first harmonic amplitude
    voltage_angle_vec[op_idx] = np.atan2(vq, -vd) * 180 / np.pi # compute voltage first harmonic angle

# To verify that the reference voltage equation is correct (amplitude and phase), let us compare the two following
# equations:
# - $v(t) = V_{\text{d}}\cos\left(\Omega_{\text{s}}t - \pi\right) -
# V_{\text{q}}\sin\left(\Omega_{\text{s}}t - \pi\right)$ ($-\pi$ is needed due to the d-axis alignment with the axis -A).
# - $v(t) = V_{\text{peak}}\sin\left(\Omega_{\text{s}}t - \varphi_{\text{V}} + \dfrac{\pi}{2}\right)$
#
# <img src="_static/motor_pwm_workflow/v_ref_comp.png" alt="" width="400">

# ### Write the .csv file containing the points for the PWM voltage optimetrics, including the voltage amplitude and phase.

voltage_peak_str_vec_uom = [f"{x}V" for x in voltage_peak_vec]
voltage_angle_str_vec_uom = [f"{x}deg" for x in voltage_angle_vec]

header_pwm = header_current_driven + ["PhaseVoltagePeak", "phiV"]
operating_points_pwm_uom = [header_pwm] + [
    list(row) for row in zip(speed_str_vec_uom, phase_advance_str_vec_uom, peak_current_str_vec_uom, voltage_peak_str_vec_uom, voltage_angle_str_vec_uom)
]

optimetrics_pwm_list = [
    [left_col[i]] + operating_points_pwm_uom[i]
    for i in range(len(operating_points_pwm_uom))
]
write_csv(PWM_OPTIMETRICS_CSV_PATH, optimetrics_pwm_list)

# Each operating point is now defined by the following variables:
# - "MachineRPM": rotor speed.
# - "PhaseAdvance": stator initial current phase advance.
# - "IPeak": stator initial current peak.
# - "PhaseVoltagePeak": peak of the refence sinusoidal voltage.
# - "phiV": initial angle of the refence sinusoidal voltage.

# The PWM voltage Optimetrics .csv file is the following:

# <img src="_static/motor_pwm_workflow/OptimetricsPWM.png" alt="" width="600">

# The current parameters are still needed to define the initialization current at each iteration:

# <img src="_static/motor_pwm_workflow/winding_init_current.png" alt="" width="600">

# ## Run the PWM Optimetrics

# Switch to the model used for the PWM analysis:

m2d.set_active_design(PWM_DESIGN_NAME)

# <img src="_static/motor_pwm_workflow/model_PWM.png" alt="" width="750">

# The PWM winding definition in Exitation --> Setup PWM Voltage Exitation is already set up in the model.

# ### Define variables in the model:

m2d["PeriodMultiplier"] = PWM_PERIOD_MULTIPLIER
m2d.variable_manager["StatorFrequency"].expression = "NumPoles/2*MachineRPM/1rpm/60" + "*1Hz"
pwm_stop_time_expr = "1/StatorFrequency*1Hz*1s*PeriodMultiplier"
m2d["SwitchingFrequency"] = PWM_SWITCHING_FREQUENCY
m2d["BusDC"] = PWM_BUS_DC_VOLTAGE * PWM_BUS_DC_MULTIPLIER
m2d["Tmin"] = PWM_TMIN
m2d["Tmax"] = PWM_TMAX

# ### Define the simulation setup:

setup_name = "MySetupAuto"
setup = m2d.create_setup(name=setup_name)
setup.props["StopTime"] = str(pwm_stop_time_expr)
setup.props["NonlinearSolverResidual"] = "0.00000001"
setup.props["OutputPerObjectCoreLoss"] = True
setup.props["OutputPerObjectSolidLoss"] = True
setup.update()

# ### Import output variables

for k, v in output_vars.items():
    m2d.create_output_variable(k, v)

# Define the transformation from ABC to dq currents. In the current driven simulation, use the command "Current":

m2d.create_output_variable("Id_peak", "2/3*(Current(WG_Ph1_P1)*cos(ThetaED)+Current(WG_Ph2_P1)*cos(ThetaED - 120deg)+Current(WG_Ph3_P1)*cos(ThetaED - 240deg))")
m2d.create_output_variable("Iq_peak", "2/3*(Current(WG_Ph1_P1)*-sin(ThetaED)+Current(WG_Ph2_P1)*-sin(ThetaED - 120deg)+Current(WG_Ph3_P1)*-sin(ThetaED - 240deg))")

# ### Import and run the optimetrics analysis

# The current driven Optimetrics is automatically setup in Maxwell:

# <img src="_static/motor_pwm_workflow/OptimetricsPWM_Maxwell.png" alt="" width="600">

# The variable "PhaseVoltageAngle" represents the phase angle in this reference equation, used by Maxwell: $v(t) = \hat{V}\sin\left(\omega t - \phi_{\text{V}}\right)$.
# Considering that the refence voltage equation defined above is $v(t) = V_{\text{peak}}\sin\left(\Omega_{\text{s}}t - \varphi_{\text{V}} + \dfrac{\pi}{2}\right)$,
# let us define the phase voltage angle to be setup in Maxwell as: $\phi_{\text{V}} = \varphi_{\text{V}} - \dfrac{\pi}{2}$.
# Looking at the model properties below:
#
# <img src="_static/motor_pwm_workflow/PhaseVoltageAngle.png" alt="" width="600">
#
# the variable "phiV" corresponds to $\varphi_{\text{V}}$ and it is specified as an
# Optimetrics variable. The variable "PhaseVoltageAngle" corresponds to $\phi_{\text{V}}$ and it is linked to the PWM
# voltage definition.

# The variables "PhaseVoltagePeak" and "PhaseVoltageAngle" related to the PWM voltage definition:

# <img src="_static/motor_pwm_workflow/PWM_UI_Maxwell.png" alt="" width="400">

# will be changed in every iteration of the Optimetrics, according to the operating point as well as "StatorFrequency".
# The variables "BusDC", "SwitchingFrequency", "Tmin" and "Tmax" will be defined before the Optimetrics and they are
# fixed.

param_sweep = m2d.parametrics.add_from_file(PWM_OPTIMETRICS_CSV_PATH, name=PWM_OPTIMETRICS_CSV_FILENAME)

# Run the parametric analysis:
#
# - NUM_CORES is the number of cores to specify in the HPC options.
# - NUM_TASKS is the number of models analyzed in parallel during the Optimetrics.

param_sweep.analyze(cores=NUM_CORES, tasks=NUM_TASKS, use_auto_settings=False)

# ## Perform The PWM Optimetrics Post-Processing

# Define the variations for the PWM Optimetrics variables "MachineRPM", "PhaseAdvance", "IPeak", "PhaseVoltagePeak" and
# "phiV". Set them all to "All" to read and store the results data related to veery operating point.

variations = {"MachineRPM": "All", "PhaseAdvance": "All", "IPeak": "All", "PhaseVoltagePeak": "All", "phiV": "All"}

# Define the output variables to write in the results file:
# - *Torque*, *Speed*, *Id*, *Iq* are reported to easily identify the operating point.
# - *Winding Losses 2D Tot*: is the total winding Joule losses due to the overall current (DC + AC), including the PWM
# effects.
# - *Winding Losses 2D DC*: is the 2D winding DC Joule losses, due to the fundamental of the stator current.
# - *Magnet Losses*.
# - *Stator Eddy Currents Losses*.
# - *Rotor Eddy Currents Losses*.

pwm_output_variables = ["Torque", "Speed", "Id", "Iq", "Winding Losses 2D Tot", "Winding Losses 2D DC", "Magnet Losses",
                        "Stator Eddy Currents Losses", "Rotor Eddy Currents Losses"]

# Make the necessary initializations. *pwm_output_row* is the array with the results for a single operating points.
# *pwm_output_mat* is the table containing all the operating points results, which will be eventually saved in the
# output file.

pwm_output_row = np.zeros(len(pwm_output_variables))
pwm_output_mat = np.zeros((n_op_points, len(pwm_output_variables)))

# Load the total solid loss data ("SolidLoss" is a variable automatically created by Maxwell):

data_solid_loss = m2d.post.get_solution_data(
    expressions=["SolidLoss"],
    setup_sweep_name=m2d.nominal_sweep,
    domain="Sweep",
    variations=variations,
    primary_sweep_variable="Time",
)

# Load the stator iron eddy current loss data ("StatorEddy" is a user defined output variable):

data_stator_eddy = m2d.post.get_solution_data(
    expressions=["StatorEddy"],
    setup_sweep_name=m2d.nominal_sweep,
    domain="Sweep",
    variations=variations,
    primary_sweep_variable="Time",
)

# Load the rotor iron eddy current loss data ("RotorEddy" is a user defined output variable):

data_rotor_eddy = m2d.post.get_solution_data(
    expressions=["RotorEddy"],
    setup_sweep_name=m2d.nominal_sweep,
    domain="Sweep",
    variations=variations,
    primary_sweep_variable="Time",
)

# Load the torque data ("Moving1.Torque" is a variable created by Maxwell):

data_torque = m2d.post.get_solution_data(
    expressions=["Moving1.Torque"],
    setup_sweep_name=m2d.nominal_sweep,
    domain="Sweep",
    variations=variations,
    primary_sweep_variable="Time",
)

# Load the d-axis current data ("Id_peak" is a user defined output variable):

data_id = m2d.post.get_solution_data(
    expressions=["Id_peak"],
    setup_sweep_name=m2d.nominal_sweep,
    domain="Sweep",
    variations=variations,
    primary_sweep_variable="Time",
)

# Load the d-axis current data ("Iq_peak" is a user defined output variable):

data_iq = m2d.post.get_solution_data(
    expressions=["Iq_peak"],
    setup_sweep_name=m2d.nominal_sweep,
    domain="Sweep",
    variations=variations,
    primary_sweep_variable="Time",
)

#  Load the winding total loss data ("WindingLoss" is a user defined output variable):

data_winding_loss = m2d.post.get_solution_data(
    expressions=["WindingLoss"],
    setup_sweep_name=m2d.nominal_sweep,
    domain="Sweep",
    variations=variations,
    primary_sweep_variable="Time",
)

# Obtain the units of measure used by Maxwell for each output quantity. The units are the same for all the operating
# points, so they are retrieved once before the loop:

torque_uom = data_torque.units_data["Moving1.Torque"]
winding_loss_uom = data_winding_loss.units_data["WindingLoss"]
solid_loss_uom = data_solid_loss.units_data["SolidLoss"]
stator_eddy_uom = data_stator_eddy.units_data["StatorEddy"]
rotor_eddy_uom = data_rotor_eddy.units_data["RotorEddy"]

# ### For each operating point, do the necessary post-processing, perform the average in the selected time window and store the results:

# Following, all the graphs related to the post-processed quantities are referred to a random operating point at 5000
# rpm. They are reported to visualize the quantities behaviors and help the explanation.

# #### Post-process torque data:

# The following operation are repeated within the for loop for each operating point.
# - Load the current variation (operating point).
# - Get the x-axis of the resulting torque array, the time.
# - Define the array index related to first and last time instant to perform the average. In this case, the average is
# performed considering the second period (PWM_PERIOD_MULTIPLIER_START = 1 and PWM_PERIOD_MULTIPLIER = 2).
# - The torque data to elaborate (only the second period is selected):

# <img src="_static/motor_pwm_workflow/TorquePWM.png" alt="" width="600">

# - Compute the average torque and use Quantity command to connect the number to the unit of measure used by Maxwell.
# - Convert to [N m], if the original unit of measure is different from [N m].

# #### Post-process current data:

# Load the data related to current operating point variation; get the d- and q-axis current array related to the
# selected time window and perform the average.

# The d- and q-axis current data to elaborate:

# <img src="_static/motor_pwm_workflow/CurrentDQ_PWM.png" alt="" width="600">

# The average value of $I_{\text{d}}$ and $I_{\text{q}}$ are considered the d- and q-axis components of the current
# fundamental harmonic.

# #### Post-process winding loss data:

# - Check the definition of the output variable "WindingLoss" in the dictionary "output_vars".
# - Load the current variation (operating point).
# - Define the array index related to first and last time instant to perform the average. In this case, the average is
# performed considering the second period (PWM_PERIOD_MULTIPLIER_START = 1 and PWM_PERIOD_MULTIPLIER = 2).
# - Compute the average of the winding loss and convert the value to [W] if a different unit of measure is used:
# - Compute the winding DC Joule losses in the active length (2D component), using the d- and q-axis currents from the PWM
# simulation.

# Below, in red the total solid winding losses, the black solid line is the active length losses:

# <img src="_static/motor_pwm_workflow/WindingLoss.png" alt="" width="600">

# The offset is due to the AC losses due to the fundamental and the (DC + AC) winding losses due to the PWM currents.
# The difference will represent the total additional winding losses with respect the DC fundamental current component.

# #### Post-process solid loss data:

# Calculate the average value of the total solid losses (winding + magnet losses), using the same approach as above:
# - Calculate the average value, based on the selected time window.
# - Convert the unit of measure to [W], if needed.

# #### Compute the magnet loss:

# Compute the average magnet loss by subtracting the winding losses from the total solid losses.

# Below, the possible behavior of the magnet losses. The graph is created by making the output variable
# MagLoss = SolidLoss - WindingLoss (not used in this procedure, only for documentation purpose).

# <img src="_static/motor_pwm_workflow/MagnetLossesPWM.png" alt="" width="600">

# #### Post-process stator eddy-current iron loss:

# Calculate the average value of the stator eddy-current losses, using the same approach as above:
# - Calculate the average value, based on the selected time window.
# - Convert the unit of measure to [W], if needed.

# <img src="_static/motor_pwm_workflow/StatorEddyPWM.png" alt="" width="600">

# #### Post-process rotor eddy-current iron loss:

# Calculate the average value of the rotor eddy-current losses, using the same approach as above:
# - Calculate the average value, based on the selected time window.
# - Convert the unit of measure to [W], if needed.

# <img src="_static/motor_pwm_workflow/RotorEddyPWM.png" alt="" width="600">

for op_idx in range(n_op_points):

    data_torque.active_variation = data_torque.variations[op_idx] # load torque data current variation

    time_values = data_torque.get_expression_data(formula="magnitude")[0] # obtain the time array

    time_frame = time_values[-1] * PWM_PERIOD_MULTIPLIER_START / PWM_PERIOD_MULTIPLIER
    time_frame_index = np.abs(time_values - time_frame).argmin()  # index for the time frame

    torque_values = data_torque.get_expression_data(formula="magnitude")[1]  # get torque data array
    torque_window = torque_values[time_frame_index:] # extract the values in the target time window

    torque_mean = Quantity(sum(torque_window) / len(torque_window), torque_uom) # compute the average torque

    torque_mean = torque_mean.to("NewtonMeter") # convert to the SI unit of measure ([N m]).


    data_id.active_variation = data_id.variations[op_idx] # get the d-axis current data variation
    id_values = data_id.get_expression_data(formula="magnitude")[1] # get d-axis current data array
    id_window = id_values[time_frame_index:] # extract the values in the target time window
    id_mean = sum(id_window) / len(id_window) # compute the average d-axis current

    data_iq.active_variation = data_iq.variations[op_idx] # get the q-axis current data variation
    iq_values = data_iq.get_expression_data(formula="magnitude")[1] # get d-axis current data array
    iq_window = iq_values[time_frame_index:] # extract the values in the target time window
    iq_mean = sum(iq_window) / len(iq_window) # compute the average q-axis current


    data_winding_loss.active_variation = data_winding_loss.variations[op_idx] # load winding loss data current variation

    winding_loss_values = data_winding_loss.get_expression_data(formula="magnitude")[1] # get winding loss data array
    winding_loss_window = winding_loss_values[time_frame_index:] # extract the values in the target time window

    winding_loss_mean = Quantity(sum(winding_loss_window) / len(winding_loss_window), winding_loss_uom) # compute the average

    winding_loss_mean = winding_loss_mean.to("W") # convert to the SI unit of measure ([W]).

    active_length_loss = 3 / 2 * STATOR_RESISTANCE_2D * (id_mean**2 + iq_mean**2) # compute DC loss component.


    data_solid_loss.active_variation = data_solid_loss.variations[op_idx] # load solid loss current variation
    solid_loss_values = data_solid_loss.get_expression_data(formula="magnitude")[1] # solid loss data array
    solid_loss_window = solid_loss_values[time_frame_index:] # extract the values in the target time window

    solid_loss_mean = Quantity(sum(solid_loss_window) / len(solid_loss_window), solid_loss_uom) # compute the average
    solid_loss_mean = solid_loss_mean.to("W") # convert to the SI unit of measure ([W]).


    magnet_loss_mean = solid_loss_mean - winding_loss_mean


    data_stator_eddy.active_variation = data_stator_eddy.variations[op_idx] # load stator EC loss current variation
    stator_eddy_values = data_stator_eddy.get_expression_data(formula="magnitude")[1] # stator EC loss data array
    stator_eddy_window = stator_eddy_values[time_frame_index:] # extract the values in the target time window
    stator_eddy_mean = Quantity(sum(stator_eddy_window) / len(stator_eddy_window), stator_eddy_uom) # compute the average
    stator_eddy_mean = stator_eddy_mean.to("W") # convert to the SI unit of measure ([W]).


    data_rotor_eddy.active_variation = data_rotor_eddy.variations[op_idx] # load rotor EC loss current variation
    rotor_eddy_values = data_rotor_eddy.get_expression_data(formula="magnitude")[1] # rotor EC loss data array
    rotor_eddy_window = rotor_eddy_values[time_frame_index:] # extract the values in the target time window
    rotor_eddy_mean = Quantity(sum(rotor_eddy_window) / len(rotor_eddy_window), rotor_eddy_uom) # compute the average
    rotor_eddy_mean = rotor_eddy_mean.to("W") # convert to the SI unit of measure ([W]).


    pwm_output_row = [torque_mean, data_torque.active_variation["MachineRPM"], id_mean, iq_mean, winding_loss_mean, active_length_loss, magnet_loss_mean, stator_eddy_mean, rotor_eddy_mean]
    pwm_output_mat[op_idx, 0: len(pwm_output_row)] = pwm_output_row # store the results in the output array

# ### Save the output .csv file

output_pwm_list = [pwm_output_variables] + pwm_output_mat.tolist()
write_csv(OUTPUT_PWM_CSV_PATH, output_pwm_list)

# ## Finish
#
# ### Save the project

m2d.save_project()
m2d.release_desktop()
# Wait 3 seconds to allow AEDT to shut down before cleaning the temporary directory.
time.sleep(5)

# ## Clean up
#
# All project files are saved in the folder ``temp_folder.name``.
# If you've run this example as a Jupyter notebook, you
# can retrieve those project files. The following cell
# removes all temporary files, including the project folder.

temp_folder.cleanup()
