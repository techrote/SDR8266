# ESP8266 comparative receiver fixture — provisional ceiling layout

**Status: PROVISIONAL OPERATOR SETUP.** On 2026-12-02 the operator taped the
three boards to an artexed gypsum-board ceiling, in a line, all board faces
down. Reported board-center spacing is 31 cm. A steel-tube curtain rail runs
20 cm below the row. Antenna-reference distances, yaw along the row, cable
routes, rail clearance from each antenna, and the board-to-position identity
map are not yet recorded. The 48-bank A/C receiver-station crossover remains
NOT-RUN until those values are measured and frozen in a new plan. The older
600 × 600 mm base with ±30° positions below is an unbuilt alternate, not the
current setup.

The operator wants positional labels that do not require retaping. Use **L/M/R**
for left/middle/right physical locations and keep those separate from durable
device aliases **A/B/C**. The intended crossover requires Board B as the fixed
source; if identity checks show B at M, L/R can be P1/P2 and A/C can cross
between them. Do not assign source/receiver roles from position alone.

See the [ceiling-line sketch](figures/esp8266-ceiling-line-layout.svg), which
shows reported spacing and rail separation while marking antenna geometry and
device aliases as unresolved.

## Ordered reconnect map — 2026-12-02 20:39 UTC

The user unplugged and reconnected the three mounted ESP8266 boards one at a
time from left to right. Each new port was queried with only firmware identity
commands; the shared serial opener configured DTR/RTS inactive before opening.
Live firmware profiles and the known A/B/C profile assignments establish:

| Position | Board | Current port | Fresh profile | Radio state |
|---|---|---|---|---|
| L | A | COM21 | RAWBURST 0.1.3, ESP8266EX, 80 MHz, 115200 | centered/off |
| M | B | COM12 | TX 0.1.18, ESP8266EX, 80 MHz, 115200 | stopped/off |
| R | C | COM24 | RAWBURST 0.1.5, ESP8266EX, 160 MHz, 460800 | centered/off |

The fresh status/off collection is
[`replug-preflight-20261202T203938Z`](../evidence/physical/esp8266-ceiling-line-20261202/replug-preflight-20261202T203938Z/collection.json),
SHA-256 `7BC957EAC081C764CE122C569FB4991D45B9CE3CFC18D2993A4EF0EDB530FAA6`;
all three profile and safe-off gates passed, with no capture, flash or TX
start. The user-directed USB replug caused the resets. COM28 remained present
as an unmatched CH340 and was not opened. COM16/COM27 remained excluded.

Do not use the saved CH340 `hardware_id` fingerprint alone as board ownership.
The observed Windows hardware IDs contain a `LOCATION` field and no `SERIAL`
field, so their hashes identify host USB paths, not unique bridges or
ESP8266s. COM12 currently reports Board B firmware while its path hash matches
the older Board C receipt. The L/M/R assignment above combines the operator's
ordered physical plug sequence with each board's distinct, live-verified
firmware profile. The current COM ports and USB paths are locators and may
change again.

## Current ceiling-line layout — operator report

The reported 31 cm is center-to-center between adjacent board bodies, not yet
the geometry input required by the plan. Measure from Board B's ESP-module
antenna reference to each outer receiver's corresponding reference. If B is at
M, the line gives opposite station bearings; record the actual bearings and
distances rather than copying the old ±30° drawing. The geometry validator
accepts measured line stations and does not require the earlier triangular
layout.

All board faces currently point down, which fixes their face direction, but
the antenna-axis yaw along the line still needs a common mark. Align the board
long edges and ESP-module antenna ends to the same global direction. Keep the
boards secured against rotation or sag; use the existing tape edges/marks for
repeatable swaps. Do not cover the module antenna area with tape.

Record the ceiling as operator-reported artexed gypsum board. Record the steel
curtain rail as a nearby conductor 20 cm below the board row and measure its
closest distance to each antenna reference. Its RF effect is unknown; keep the
rail and cable paths fixed for every block and include them in the station
description. The earlier roughly-two-amp parallel power cable remains a
possible station factor; its type, exact load, final route and antenna clearance
are unmeasured.

The earlier read-only USB enumeration after the cable change saw two expected
CH340 paths and no expected Board B path. At that time the L/M/R-to-A/B/C map
was unknown. The later ordered reconnect and profile-verified map is recorded
above. COM28 remains an unmatched CH340; do not use it to infer any board.

## Reported nearby power lead

On 2026-12-02, the operator reported a power cable very close and parallel to
the present devboard layout, carrying roughly a couple of amps. Its type
(AC/DC), exact current, switching content, length, route and distance from each
antenna reference point have not been measured. Treat it as a station-environment
confound, not evidence that it has already caused RF interference. The operator
can reroute the existing cable and boards while they remain plugged in. Keep
the lead away from the source-to-receiver paths, avoid pulling on connectors,
and record its final path and closest measured distance. If it cannot be moved,
record its path, material, distance and known load in the frozen geometry.

## Earlier loose-wire photo — superseded by the ceiling report

On 2026-12-02, the operator supplied a photo and reported approximately 35 cm
between boards; the red arrows indicate their facing directions. This is not
yet measured antenna-reference geometry: the distance endpoints and method
are unspecified, and the perspective photo supplies no scale. The boards
appear to hang freely at different heights and orientations. A metal curtain
rail and eyelets are also close to the setup. Record these as provisional
observations, not as a frozen layout or proof of RF effect.

For the crossover, use the ESP module antenna reference point on each board,
not USB connectors or board edges. Keep Board B at fixed S and measure each
receiver station from B's antenna reference. A 35 cm source-to-receiver radius
is usable if that is the measured geometry; the current 30 cm drawing is only a
nominal design target. Put S, P1 and P2 antenna references in one horizontal
plane, fix the boards against swinging, and use the same board-face/antenna-axis
orientation at both receiver stations. Do not point each board differently
just to face its nearest neighbor. If the metal rail cannot be moved away,
record its distance and keep the station environment unchanged through the run.

## Earlier alternate layout — nonconductive base, not current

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
viewed from above. Mark an arrow along each board's PCB antenna axis and keep
all three arrows on the 0-degree line at both receiver stations. Receiver yaw
is therefore the same at P1 and P2; keep the same board face up too. This
prevents rotating a board as it moves between stations. The ±30-degree source
bearing remains part of each station's geometry. The yaw marks define
repeatable orientation; they are not antenna-gain or polarization
measurements.

The [top-view drawing](figures/esp8266-crossover-rig.svg) shows this alternate
dimensioned arrangement. A possible P0 reference station is only conceptual:
it has no frozen radius, geometry or role and is not part of the current rig or
48-bank plan. A powered board there changes the setup and requires positive
identity, authorization, a successor protocol, and recorded geometry and
all-board safe-off checks.

## Optional floor/base alternative — not current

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
  yaw. Keep the PCB antenna-axis arrow on the 0-degree centerline at S, P1 and
  P2; keep the face-up direction the same.
- Route the existing USB cables away from the direct source-to-receiver paths.
  Give each cradle its own fixed exit route, then run the cables around the
  outside edge toward the host. Use slack loops and plastic strain relief so a
  cable cannot pull a board out of its mark. Do not add RF cables or modify a
  board.

Keep the three antenna reference points in one horizontal plane. Record that
plane's height from a clearly named datum and record the source height, source
yaw and source USB route. Geometry schema `/2` and plan schema `/4` now bind
Board B's height, orientation, cable route, nearby conductors and fixation in
both the overall geometry hash and a separate source-setup hash carried into
the plan and block receipts. Record the surface and its material. Keep the host,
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
| `coordinate_datum.source_point` | Board B antenna reference point and named height datum; numeric height, orientation, cable route, nearby conductors and fixation are separately bound under `source` |
| `coordinate_datum.receiver_point` | Receiver antenna reference point used for both A and C |
| `coordinate_datum.bearing_zero_mark` | Physical S-to-midpoint centerline mark |
| `bearing_convention` | Degrees clockwise from the centerline, viewed from above |
| `height_datum` | Exact surface/plane used for antenna-center heights |
| `orientation_convention` | PCB antenna-axis arrow; 0 degrees is +x, yaw clockwise from above; same receiver yaw at P1 and P2 |
| `P1/P2.distance_cm_from_B` | Measured antenna-reference-point distance |
| `P1/P2.bearing_deg_from_B` | Measured bearing from the centerline |
| `P1/P2.height_cm` | Measured height from the stated datum |
| `P1/P2.orientation_deg` | Measured yaw under the stated convention |
| `distance_method` | Tool, endpoints and resolution used |
| `cable_route` | Exit direction and fixed path for that cradle |
| `nearby_conductors` | Observed objects/materials and approximate distances, or explicit NONE_OBSERVED |
| `placement_fixation` | Cradle, marks and restraint used to reproduce the position |

The plan freezer accepts geometry schema `/2` through
`tools/preregister_raw32_longcode_crossover.py --positions-json <file>` and
binds the source setup into plan schema `/4`. Do not copy coordinates from test
fixtures: those numbers are synthetic. Freeze a new plan only after the rig has
been assembled, measured and photographed. Keep the four A/C-by-P1/P2 results
separate. Interpret each P1/P2 contrast as a **station bundle** including
location and bearing, receiver orientation, cable path and fixation, and local
environment, not a pure translation effect. Retain the fixed 48-bank schedule
and analysis rules unless a separately reviewed protocol version changes them.

## Scope and interpretation

This is a mechanical fixture for Boards A, B and C, which are the only boards
currently identified and authorized for physical operation. Additional boards
remain outside the current rig and physical scope until positively identified,
authorized and included in a successor plan. Any nominal spacing is a
repeatability choice, not an RF calibration distance. Results remain
comparative receiver/source
observations under this room layout, not calibrated field strength, EIRP,
sensitivity, bandwidth, or compliance measurements.
