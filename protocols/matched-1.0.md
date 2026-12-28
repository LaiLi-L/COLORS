# Primitives-Contrasts · matched-1.0

This protocol measures whether a manipulation policy follows a change in a command and whether it can carry out a familiar command after an object permutation. The registry key is `colors_matched`. All actions use the same Panda station, camera calibration and success conditions.

## Unit of analysis

A semantic task specifies a named color, a shape and a destination. A physical episode also fixes object coordinates, colors, shapes and the instruction. A scene contains the Cartesian product of two colors and two shapes. Its eight possible queries address one object and one of two destinations. The color and shape identify exactly one object.

The fixed instruction template is *Place the {color} {shape} {destination}.* Only the selected phrase changes in a language intervention. A position intervention holds the instruction constant and cyclically moves all four objects into the other registered slots.

## Semantic partition

Each word has a binary code given by its column below. These codes are independent of physical position.

| Factor | Code 0 | Code 1 |
| --- | --- | --- |
| Color | red, blue, purple | green, yellow, orange |
| Shape | cube, cuboid | cylinder, triangular prism |
| Destination | left, front, front left, front right, on | right, behind, back right, back left, inside |

The destination names in this table abbreviate the registered phrases. Eight refer to the center marker. The other two refer to the raised platform and the tray. The full text comes from `colors.station.phrase`.

For codes \(c,s,g\), the split bit is \((c+s+g)\bmod 2\). Train, validation and in-distribution (ID) evaluation use bit 0. Test uses bit 1. Both halves contain exactly 120 triples. On each side, each of the 24 color–shape pairs occurs with five destinations, each of the 60 color–destination pairs with two shapes and each of the 40 shape–destination pairs with three colors. The held-out unit is the **instructed triple**. Objects, two-factor combinations and individual words remain visible in training.

## Scene construction

Nominal horizontal positions are −180, −60, 60 and 180 mm. The nominal depth is −116 mm. Jitter is uniform within ±9 mm horizontally and ±12 mm in depth. The registry shuffles internal object identifiers separately. The slot schedule balances target position for every instruction. Comparison scenes use the very same sampled coordinates across rotations.

| Partition | Crossed scenes | Control scenes | Instructions per scene | Episodes |
| --- | ---: | ---: | --- | ---: |
| Train | 780 | 360 | 4 crossed, 8 control | 6,000 |
| Validation | 30 | 0 | 4 | 120 |
| Evaluation | 120 | 240 | 8 | 2,880 |

**Crossed blocks.** Pair corresponding words across the two code columns. This gives 3 × 2 × 5 vocabulary blocks. A change in any one phrase flips the split bit. Each evaluation block uses four rotations of one layout. Each rotation contains four ID and four held-out instructions.

**Control blocks.** Pair words within each code column. Two-word columns give one pair. Longer columns give cyclic adjacent pairs, including last and first. This gives 6 × 2 × 10 vocabulary blocks. Each has two evaluation rotations. All eight instructions in a rotation have the same split bit. Sixty blocks use ID and sixty use held-out triples.

**Training.** The crossed blocks supply 26 layouts per instruction, with four permitted prompts per layout. Each training instruction also belongs to four control blocks with six layouts each. These 50 demonstrations put the target in each slot 12 or 13 times. All prompts for a layout share the same approach timing and clearance. The first replicate starts with the canonical controller schedule. Later replicates start with a schedule derived from the scene seed. Each demonstration stores the actions executed by the closed-loop expert.

**Acceptance.** Each trajectory must pass strict placement and first-grasp checks. If any prompt fails, resample the coordinates of the entire training scene and rerun every prompt. Validation and evaluation layouts stay fixed. Every trial counts in the feasibility denominator. Only the training split includes action sequences.

**Approach quality.** Let `t` denote the index of the first positive gripper command. Through the observation preceding that command, the target center must stay within 2 mm of its reset position in the tabletop plane, with tilt at most 10°. At `t` the end effector must be within 5 mm of the target's registered horizontal position. If one prompt exceeds a limit, repeat the whole group from the identical physical reset with 32 approach steps, 30 descent steps and 150 mm clearance. Verify the initial simulator state, every outcome and all three bounds again. Every training trajectory contains 200 actions at 20 Hz.

The frozen roster records each coordinate retry and the 108 of 1,140 training scenes using this shared approach in `colors/resources/matched.json`. The action schedule contributes to the shard manifest. The replay panel includes all 596 trajectories from those scenes, all retried layouts, all 120 instructions and every demonstration index.

## Evaluation

Each triple is evaluated 12 times, four in crossed and eight in control scenes, exactly three times per target slot. Run the 1,440 ID and 1,440 test episodes in one randomized roster. Use validation for checkpoint selection, reset the policy before each trial and keep evaluation state, IDs and metadata outside the policy.

Color, shape and destination each define four unordered edges per eight-query scene. Position pairs adjacent rotations (0, 1) and (2, 3) where present. Each axis contains 480 crossed, 480 ID control and 480 held-out control pairs. Report the two endpoint success rates, success on both endpoints, discordance, first-grasp correctness and all-eight success. Report results separately for these three conditions. Edges share endpoints. A count of 5,760 pairs describes 2,880 executions and does not supply 5,760 independent trials.

The crossed intervention changes both a phrase and exposure status. A control intervention preserves exposure status but uses different vocabulary pairings. Use the two panels to describe response patterns. Their raw difference cannot isolate the effect of exposure alone.

## Reproduction

`colors-bench check-catalog --suite colors_matched` verifies the four partitions, all demonstration bindings, millimeter-rounded scene disjointness, slot counts, pairings and motion schedule digests. `colors-bench check-mix --suite colors_matched --train colors_matched --fail-on-overlap` checks a training plan for held-out semantic exposure. Document external pretraining and any additional training sources separately.

The source distribution includes the collection, camera reconstruction, certification and packaging programs in `scripts/`. The public Python API reads the frozen roster on every platform. Physical replay is evaluated separately from pixel agreement, which can vary by graphics driver.
