Twin Builder
~~~~~~~~~~~~

These examples use PyAEDT to show Twin Builder capabilities.

.. grid:: 2

   .. grid-item-card:: Static ROM
      :padding: 2 2 2 2
      :link: ../../low_frequency/general/twin_builder/static_rom
      :link-type: doc

      .. image:: ../../low_frequency/general/twin_builder/_static/static_rom.png
         :alt: Static ROM
         :width: 250px
         :height: 200px
         :align: center

      This example shows how to create a static reduced order model (ROM) in Twin Builder and run a transient simulation.

   .. grid-item-card:: Dynamic ROM
      :padding: 2 2 2 2
      :link: ../../low_frequency/general/twin_builder/dynamic_rom
      :link-type: doc

      .. image:: ../../low_frequency/general/twin_builder/_static/dynamic_rom_plot.png
         :alt: Dynamic ROM plot
         :width: 250px
         :height: 200px
         :align: center

      This example shows how to use PyAEDT to create a dynamic reduced order model (ROM) in Twin Builder and run a Twin Builder time-domain simulation.

   .. grid-item-card:: LTI ROM
      :padding: 2 2 2 2
      :link: ../../low_frequency/general/twin_builder/lti_rom_sml
      :link-type: doc

      .. image:: ../../low_frequency/general/twin_builder/_static/lti_rom.png
         :alt: LTI ROM plot
         :width: 250px
         :height: 200px
         :align: center

      This example shows how you can use PyAEDT to create a Linear Time Invariant (LTI) ROM in Twin Builder
      and run a Twin Builder time-domain simulation.

   .. grid-item-card:: RLC Filter
      :padding: 2 2 2 2
      :link: ../../low_frequency/general/twin_builder/rlc_filter
      :link-type: doc

      .. image:: ../../low_frequency/general/twin_builder/_static/rlc_filter.png
         :alt: RLC Filter plot
         :width: 250px
         :height: 200px
         :align: center

      This example shows how to use PyAEDT to create a Twin Builder RLC filter and run a Twin Builder time-domain simulation.
      The example focuses on the post-processing of the simulation results to study how the parametric sweep affects the circuit response.

.. toctree::
   :hidden:

   ../../low_frequency/general/twin_builder/dynamic_rom
   ../../low_frequency/general/twin_builder/static_rom
   ../../low_frequency/general/twin_builder/lti_rom_sml
   ../../low_frequency/general/twin_builder/rlc_filter