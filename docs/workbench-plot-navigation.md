# Workbench plot navigation

The spectrum and waterfall share a frequency view. The interaction stays on
the plot canvas, so the tuning fields and replay controls keep their normal
mouse and keyboard behavior.

- Scroll over either plot to zoom frequency around the pointer.
- Left-drag either plot to pan the shared frequency view.
- Double-click either plot to restore the full displayed band.
- Changing DSP settings preserves the current view. Loading a new capture or
  regenerating the synthetic fixture restores the full band.

The view is bounded to the displayed complex-baseband band, based on the
current sample-rate metadata. The existing axis continues to label that rate
as assumed, measured, generated or metadata-derived; zooming does not calibrate
the sample clock or frequency.

The waterfall now timestamps each analysis frame at its center sample. The
axis shows capture-relative microseconds, milliseconds or seconds using the
same rate basis label as the frequency axis. When a capture has more than 100
frames, the display keeps the latest 100 but retains their offsets from the
start of the complete record. A sample rate marked assumed therefore produces
assumed time coordinates; the view does not establish physical sample timing.
