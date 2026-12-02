# ESP8266 comparative receiver fixture — proposed design

**Status: DESIGN ONLY.** The rig has not been built and its geometry has not
been measured. It is intended to replace the current loose, wire-hung layout
with a repeatable fixture for the already-qualified 48-bank A/C receiver-by-
position crossover. The existing experiment remains NOT-RUN until actual
geometry is recorded and frozen in a new plan.

## Layout

Use Board B as the fixed source at S. Mark a 0-degree centerline from S toward
the midpoint of the two receiver positions. Place the antenna reference points
for P1 and P2 on a 300 mm radius at symmetric bearings of 330 and 30 degrees,
viewed clockwise from above. With +y toward P1, their nominal coordinates are
S=(0,0), P1=(259.81,+150.00) mm, and P2=(259.81,−150.00) mm. This gives both
source-to-receiver distances of 300 mm and a 300 mm separation between P1 and
P2. Those are proposed fixture dimensions based on the reported approximate
30 cm spacing, not measured values. Measure the built positions before
entering them in the plan.

Use the 0-degree centerline as the yaw zero too, with yaw increasing clockwise
viewed from above. Mark an arrow along each board's PCB antenna axis. The
receivers point that arrow toward S, giving target yaw values of 150 degrees
at P1 and 210 degrees at P2. Keep the same board face up at both cradles. These
angles define repeatable orientation; they are not assumed antenna gain or
polarization measurements.

The [top-view drawing](figures/esp8266-crossover-rig.svg) shows the same
dimensioned arrangement. A second nonconductive holder can be added at P0 on
the centerline for a future reference receiver. P0 is not part of the current
48-bank plan; adding a powered board there changes the setup and requires a
successor protocol and authorization for that positively identified board.

## Build with ordinary materials

- One rigid, nonconductive base about 600 × 600 mm: foamboard, corrugated
  polypropylene, acrylic, or dry wood. Avoid a metal base or metal fasteners
  near the radios.
- Three adjustable board cradles at S, P1, and P2. Plastic clips, nylon
  fasteners, hook-and-loop straps, or slotted plastic holders work. Do not put
  a clamp or strap over an antenna trace or module antenna area.
- A nonconductive measuring line and angle template. Pivot the 300 mm line at
  the source antenna mark, draw the radius, and mark the two receiver bearings
  from the 0-degree centerline. The line and angle template are setup aids and
  should be removed before captures.
- Board and cable marks at every cradle. Hold each PCB at a fixed height and
  yaw. Put the receiver antenna axis toward Board B at both P1 and P2; keep
  Board B's antenna axis on the 0-degree centerline.
- Route the existing USB cables away from the direct source-to-receiver paths.
  Give each cradle its own fixed exit route, then run the cables around the
  outside edge toward the host. Use slack loops and plastic strain relief so a
  cable cannot pull a board out of its mark. Do not add RF cables or modify a
  board.

Keep the three antenna reference points in one horizontal plane. Record that
plane's height from a clearly named datum and include the source height in the
source-point description. Record the surface and its material. Keep the host,
USB hub and power supplies behind the source along the marked cable route. Aim
to keep large conductors and moving objects at least 1 m from the fixture; if
the room cannot meet that spacing, list the objects and their distances rather
than calling the area clear. This fixture improves placement repeatability; it
does not remove room reflections or calibrate RF power.

## Cross-over procedure

Keep B fixed at S for the complete experiment. In each scheduled block, place
A and C in the positions specified by the frozen schedule; swap only the
receiver boards between the two marked cradles. The frame, source, cables,
antenna height, yaw, table, host position and nearby objects stay fixed. Take
one top-view and one side-view setup photo before the first block and after
each position swap, with the board labels visible. Photos document placement;
they do not replace measured coordinates.

Before freezing a plan, measure the antenna reference point (the center of the
module's printed antenna element, or its documented feed/reference point) to
the corresponding source/receiver point, not PCB centers or USB sockets.
Measure each distance and height twice with the fixture unloaded and loaded;
resolve disagreement before the plan is frozen. Record actual values, not the
nominal 300 mm, in the existing position-geometry schema:

| Field | What to record |
|---|---|
| `coordinate_datum.source_point` | Board B antenna reference point and its height datum |
| `coordinate_datum.receiver_point` | Receiver antenna reference point used for both A and C |
| `coordinate_datum.bearing_zero_mark` | Physical S-to-midpoint centerline mark |
| `bearing_convention` | Degrees clockwise from the centerline, viewed from above |
| `height_datum` | Exact surface/plane used for antenna-center heights |
| `orientation_convention` | PCB antenna-axis arrow; 0 degrees is +x, yaw clockwise from above |
| `P1/P2.distance_cm_from_B` | Measured antenna-reference-point distance |
| `P1/P2.bearing_deg_from_B` | Measured bearing from the centerline |
| `P1/P2.height_cm` | Measured height from the stated datum |
| `P1/P2.orientation_deg` | Measured yaw under the stated convention |
| `distance_method` | Tool, endpoints and resolution used |
| `cable_route` | Exit direction and fixed path for that cradle |
| `nearby_conductors` | Observed objects/materials and approximate distances, or explicit NONE_OBSERVED |
| `placement_fixation` | Cradle, marks and restraint used to reproduce the position |

The current plan freezer accepts this geometry through
`tools/preregister_raw32_longcode_crossover.py --positions-json <file>`. Do not
copy coordinates from test fixtures: those numbers are synthetic. Freeze a new
plan only after the rig has been assembled, measured and photographed. Keep
the four A/C-by-P1/P2 results separate and use the frozen 48-bank schedule and
analysis unchanged.

## Scope and interpretation

This is a mechanical fixture for Boards A, B and C, which are the only boards
currently identified and authorized for physical operation. Additional boards
can use the spare cradle positions after they are positively identified and a
separate plan records their role; their presence alone does not add them to the
current physical scope. The 300 mm spacing is a repeatability choice, not an
RF calibration distance. Results remain comparative receiver/source
observations under this room layout, not calibrated field strength, EIRP,
sensitivity, bandwidth, or compliance measurements.
