"""Whole-body placements for two to four people: where each one is in the frame, what holds their weight, which way
they face, what their hands do and, as a directed act in neutral words, where their bodies meet. Shared by every
target: the bodies of a placement are known to fit together, whatever model the prompt is written for.
"""

import re
from itertools import permutations

MOST_PEOPLE = 4
# How the two to four people of an adult image are placed: whole placements whose bodies are known to fit together,
# chosen for the idea's act by one short call (pick_placements) and dealt by code. A position dealt to the main person
# alone (POSES) left the partners to the writer, and live sets put a partner against the back of someone lying on it or
# beneath someone lying face down. Each person's text says where they are in the frame, what holds their weight, which
# way they face, what their hands do and, as a directed act in neutral words, where their body meets another's
# ("entering A from behind", "entering B from below" said by the one beneath). Live writers given only where bodies
# touch copied it word for word and left the act out, and given "astride" alone had the one on top do the entering.
# The letters are the people until the pick says who is who.
# views: the camera sides that show where the placement's bodies join, said of the main person (the one entered).
# Rendered tests (2026-12-09, the owner's Krea 2 workflow) showed the joining itself only from the side that faces it:
# a rider from behind and a little below, a rider facing away from the front and low, a pair from behind from the side
# or three-quarter from behind at hip height. From the side a rider hid it and from three-quarter in front and high a
# rider facing away hid it, in every image.
LETTERS = ("A", "B", "C", "D")
VIEWS = {"front": "from the front", "three-quarter": "three-quarter from the front", "side": "from the side",
         "above": "from directly above", "behind-low": "from behind and a little below, at hip height",
         "behind": "three-quarter from behind, at hip height", "front-low": "from the front, low at hip height",
         "side-low": "from the side, low at hip height"}
# Views that carry their own height: the camera says no other one with them.
OWN_HEIGHT = frozenset({"above", "behind-low", "behind", "front-low", "side-low"})


def _placement(key, name, views, *people, roles=None, cameras=(), entered=None, own=None):
    """One placement, written once for every pair of genders. views: the sides proven for a woman receiving its act,
    and for groups (VIEWS); roles: what each letter is called by where they are, with slots filled by gender
    (worded: "the {noun} behind"); cameras: the cameras proven in renders for those receiving the act they list
    (_camera), used before the views; entered: the genders the one receiving its act may have (fits), by renders. A
    placement without "entered" is not restricted. own: for the letter entered, where a man's own genitals are and
    their state, in neutral words, dealt when that person is a man."""
    return {"id": key, "name": name, "views": views, "people": len(people), **dict(zip(LETTERS, people)),
            **({"roles": roles} if roles else {}), **({"cameras": cameras} if cameras else {}),
            **({"entered": entered} if entered else {}), **({"own": own} if own else {})}


# Where an entered man's own genitals are (own). From behind: hard, hanging between the thighs, as the render wording
# the owner approved; said limp, they were drawn hanging from the front of a thigh. Seated or face up: up against his
# stomach above the joining; left to the writer, it said "beneath him" and the render drew none of his own.
_OWN_BEHIND = "hard, hanging down between {his} thighs, below where their bodies join"
_OWN_FRONT = "hard, standing up against {his} stomach in plain view, above where their bodies join"


def _camera(text, entered, pov=None, **people):
    """One camera proven in renders: its words (slots: {B} is B's role, {B:his} B's pronoun), the genders of those
    receiving the act it is proven for, and, for a first-person one, whose eyes it is (pov) and the placement texts it
    changes for that view (people, by letter)."""
    return {"camera": text, "entered": entered, **({"pov": pov} if pov else {}), **({"people": people} if people else {})}


# Who a placement is proven for, as the one receiving its act. Renders with Krea 2 and the owner's workflow
# (quality-artifacts/tasks/krea-reference/lessons.md): the views were proven with a woman receiving; the cameras with a
# man receiving (expF to expL). A woman entering someone is turned round (pick.turned), so these are about the body
# that is entered, pressed against, or whose genitals a mouth is on.
WOMAN, MAN, BOTH = ("female",), ("male",), ("female", "male")


PLACEMENTS = (
    # two people
    # A man lying back with the other kneeling between his knees: two bodies side by side, never joined, in every
    # render.
    _placement("lying-back-kneeling-between", "one lying back with the knees apart, the other kneeling upright "
               "between them", ("three-quarter", "front"),
               "lies on the back on the left of the frame, head and shoulders on a pillow, knees bent and apart, feet "
               "flat on the surface; arms above the head; face toward B",
               "kneels upright between A's knees on the right of the frame, facing A, entering A from the front; both "
               "hands holding A's thighs; face toward A, in profile to the camera",
               roles={"A": "the {noun} lying back", "B": "the kneeling {noun}"}, entered=WOMAN),
    # A man astride, seen from behind: he had no genitals of his own in every render.
    _placement("astride-upright", "one sitting upright astride the other, who lies back", ("behind-low", "behind"),
               "lies on the back along the bottom of the frame, head on a pillow on the left, entering B from below; "
               "hands on B's hips; face up toward B",
               "sits upright astride A's hips, facing A's head, knees on the surface on either side of A's waist; "
               "hands flat on A's chest; face toward the camera",
               roles={"A": "the {noun} lying back", "B": "the {noun} on top"}, entered=WOMAN),
    _placement("astride-facing-away", "one sitting astride the other, who lies back, facing their feet",
               ("front-low",),
               "lies on the back along the bottom of the frame, head on a pillow on the left, entering B from below; "
               "hands on B's hips; face up toward B",
               # Leaning back on the hands with the knees apart: leaning forward onto the knees, the rider hid the
               # joining.
               "sits astride A's hips, facing A's feet and the camera, knees bent and wide apart, leaning back on both "
               "hands on the surface behind; face toward the camera",
               roles={"A": "the {noun} on the bottom", "B": "the {noun} on top"},
               cameras=(_camera("a frontal close-up view low at hip height", MAN),
                        _camera("looking up from {A}", MAN, pov="A",
                                B="sits astride A's hips facing A's feet, back and buttocks toward the camera, legs "
                                  "spread apart, leaning back on both hands; head turned back over {his} shoulder "
                                  "toward the camera")),
               entered=BOTH, own={"B": _OWN_FRONT}),
    # A man lying back with the other lying over him: the entering part outside him, the one above gone, in renders.
    _placement("lying-back-other-above", "one lying back, the other lying over them face to face",
               ("three-quarter", "front"),
               # Upper bodies apart and no arms around each other: with chests close and arms around the back, the
               # images showed an embrace with the act hidden.
               "lies on the back along the bottom of the frame, head on a pillow on the left, knees raised wide apart "
               "on either side of B's hips; hands on B's forearms; face up toward B",
               "lies over A between A's knees, propped high on straightened arms on either side of A's chest, upper "
               "body raised away from A's, hips against A's hips, entering A from the front; face looking down at A",
               roles={"A": "the {noun} lying back", "B": "the {noun} on top"}, entered=WOMAN),
    _placement("all-fours-kneeling-behind", "one on all fours, the other kneeling upright behind", ("side", "behind"),
               "is on all fours on the left of the frame, hands and knees on the surface, back level, head toward the "
               "left edge; head turned back toward the camera",
               "kneels upright behind A on the right of the frame, knees between A's knees, facing A's back, entering "
               "A from behind; both hands on A's hips; face toward the camera",
               roles={"A": "the {noun} on all fours", "B": "the {noun} behind"},
               cameras=(_camera("a medium shot from the side at hip height", MAN),
                        _camera("a low-angle shot from below at the side, the bodies towering", MAN),
                        _camera("a close-up of their lower bodies from the side, focusing on where their bodies join",
                                MAN),
                        _camera("looking down from {B}", MAN, pov="B",
                                A="is on all fours, hands and knees on the surface, back level; head turned back over "
                                  "{his} shoulder, looking up at the camera")),
               entered=BOTH, own={"A": _OWN_BEHIND}),
    _placement("chest-down-kneeling-behind", "one kneeling with the chest down and the hips raised, the other "
               "kneeling upright behind", ("side", "behind"),
               "kneels on the left of the frame with the chest and one cheek on the surface, hips raised, arms "
               "stretched forward; face turned toward the camera",
               "kneels upright behind A on the right of the frame, knees between A's knees, facing A's back, entering "
               "A from behind; both hands on A's hips; face looking down at A",
               roles={"A": "the {noun} in front", "B": "the {noun} behind"},
               cameras=(_camera("a medium shot from the side at eye level", MAN),
                        _camera("a close-up from the side, low, focusing on where their bodies join", MAN)),
               entered=BOTH, own={"A": _OWN_BEHIND}),
    # A man bent forward seen from behind and below: the camera went behind the one standing; from the side it showed.
    _placement("bent-forward-standing-behind", "one bent forward with the forearms on a surface, the other standing "
               "close behind", ("behind-low",),
               "stands bent forward at the hips on the left of the frame, forearms resting on a surface edge at hip "
               "height, feet apart; head turned toward the camera",
               "stands close behind A on the right of the frame, facing A's back, entering A from behind; both hands "
               "on A's hips; face toward the camera",
               roles={"A": "the {noun} bent over", "B": "the {noun} standing"},
               cameras=(_camera("a medium shot from the side at hip height", MAN),), entered=BOTH,
               own={"A": _OWN_BEHIND}),
    # From the side or three-quarter behind, the bodies hid the joining; from behind and a little below it showed. A
    # man against the wall seen from the side hid it too.
    _placement("against-the-wall-behind", "one facing a wall with the hands flat on it, the other close behind",
               ("behind-low",),
               # Hips back and upper bodies apart: chest against back with hands over hands rendered as an embrace.
               "stands facing a wall on the left of the frame, bent a little forward at the hips with the back arched, "
               "palms flat on the wall at shoulder height, feet apart; head turned toward the camera",
               "stands close behind A, hips against A's hips, upper body upright and apart from A's back, entering A "
               "from behind; both hands on A's hips; face toward the camera",
               roles={"A": "the {noun} against the wall", "B": "the {noun} behind"}, entered=WOMAN),
    _placement("lying-on-sides-one-behind", "both lying on their sides, one close behind the other, the top leg "
               "raised", ("front-low", "front"),
               "lies on the side nearer the camera, facing the camera, head on a pillow on the left, top leg raised "
               "high and held up by B; one hand on the pillow; face toward the camera",
               "lies on the side behind A, facing A's back, chest against A's back, entering A from behind; top hand "
               "holding A's raised knee; face over A's shoulder, toward the camera",
               roles={"A": "the {noun} in front", "B": "the {noun} behind"},
               cameras=(_camera("a medium shot from the front, low at hip height", MAN),), entered=BOTH,
               own={"A": "hard, resting against {his} lower stomach in front of {him}, above where their bodies join"}),
    # A man on a lap face to face: left out for him after renders.
    _placement("lap-face-to-face", "one sitting astride the lap of the other, who sits, face to face",
               ("behind-low", "behind"),
               "sits on the edge of a bed or a chair in the centre of the frame, feet on the floor, entering B from "
               "below; hands on B's hips; face up toward B",
               "sits astride A's lap facing A, knees on the seat on either side of A's thighs, leaning back; hands on "
               "A's knees behind them; head tipped back",
               roles={"A": "the seated {noun}", "B": "the {noun} on top"}, entered=WOMAN),
    # Leaning back, not arms around the neck and faces together: rendered that way it was an embrace in three of
    # three live sets, the joining hidden between the bodies.
    _placement("lap-facing-the-camera", "one sitting on the lap of the other, who sits behind them, both facing the "
               "camera", ("front-low",),
               "sits on the edge of a bed or a chair, farther from the camera, feet on the floor, leaning back a "
               "little, entering B from below; hands holding B's thighs apart; face beside B's shoulder, toward the "
               "camera",
               # Knees pulled up wide over the other's thighs and leaning far back: with the feet together on the
               # floor, the images showed someone sitting on a lap and nothing more, and a man sitting upright hid the
               # joining behind his own genitals in every render.
               "sits on A's lap facing the camera, leaning far back against A's chest, knees pulled up and spread wide "
               "apart over the outside of A's thighs; hands on {his} own knees; face toward the camera",
               roles={"B": "the {noun} in front", "A": "the {noun} behind"},
               cameras=(_camera("a close-up low at hip height from the front", MAN),), entered=BOTH,
               own={"B": _OWN_FRONT}),
    # From the side, a woman's raised thighs hid the joining or the entering part lay on a thigh; a man's showed it.
    _placement("edge-legs-raised-standing", "one lying back at the edge of a raised surface with the legs raised, the "
               "other standing at the edge", ("three-quarter",),
               "lies on the back on a bed or a table on the left of the frame, hips at its edge, legs raised high and "
               "spread apart; hands gripping the surface; face up toward B",
               "stands on the floor at the edge on the right of the frame, between A's legs, facing A, entering A "
               "from the front; both hands holding A's thighs; face looking down at A",
               roles={"A": "the {noun} on {his} back", "B": "the {noun} standing"},
               cameras=(_camera("a medium shot from the side at hip height", MAN),
                        _camera("a medium shot from a high angle, looking down", MAN),
                        _camera("looking down from {B} between {A:his} legs", MAN, pov="B",
                                A="lies on the back at the edge, legs raised high and spread apart; eyes looking up "
                                  "at the camera")),
               entered=BOTH, own={"A": "hard, resting on {his} stomach in plain view, above where their bodies join"}),
    _placement("kneeling-close-before-standing", "one kneeling upright close in front of the other, who stands",
               ("side", "three-quarter"),
               "stands on the right of the frame facing B, feet apart; one hand resting on B's head, the other at the "
               "side; face looking down at B",
               "kneels upright on both knees on the left of the frame, close in front of A's hips and facing A, mouth "
               "between A's legs; both hands on A's thighs; face toward A, in profile to the camera",
               roles={"B": "the kneeling {noun}", "A": "the standing {noun}"},
               # The knees in the camera words: a low close-up of the mouth alone was drawn with both men standing and a
               # hand instead.
               cameras=(_camera("a low angle shot from the side of {B} on {B:his} knees on the floor, focusing on "
                                "{B:his} mouth at {A}'s hips", MAN),
                        _camera("looking down from {A}", MAN, pov="A",
                                B="kneels upright on both knees close in front of A's hips, facing A; both hands on "
                                  "A's thighs; eyes looking up at the camera")),
               entered=BOTH),
    _placement("sitting-edge-kneeling-between", "one sitting on an edge with the knees apart, the other kneeling on "
               "the floor between them", ("side", "three-quarter"),
               "sits on the edge of a bed or a sofa on the right of the frame, knees apart, feet on the floor, "
               "leaning back on both hands; face looking down at B",
               "kneels on the floor between A's knees on the left of the frame, facing A, mouth between A's legs; "
               "both hands on A's thighs; eyes raised toward A",
               roles={"B": "the kneeling {noun}", "A": "the seated {noun}"},
               cameras=(_camera("a medium close-up from the side, focusing on {B:his} mouth", MAN),), entered=BOTH),
    _placement("lying-back-other-lying-between", "one lying back with the knees apart, the other lying on the front "
               "between them", ("side", "three-quarter", "above"),
               "lies on the back on the left of the frame, head on a pillow, knees bent and apart; one hand in B's "
               "hair; face toward B",
               "lies on the front between A's knees on the right of the frame, propped on both forearms, mouth "
               "between A's legs; hands on A's thighs; eyes raised toward A",
               roles={"B": "the {noun} lying between {A:his} legs", "A": "the {noun} lying back"},
               cameras=(_camera("a medium close-up slightly above, focusing on {B:his} mouth", MAN),
                        _camera("looking down from {A}", MAN, pov="A",
                                B="lies on the front between A's knees, propped on both forearms, face between A's "
                                  "thighs; eyes looking directly up at the camera"),
                        _camera("taken from a high angle, {A}'s hips in the foreground and {B}'s face behind them",
                                MAN)),
               entered=BOTH),
    _placement("kneeling-astride-head", "one lying back, the other kneeling upright astride their head",
               ("side", "three-quarter"),
               "lies on the back along the bottom of the frame, head on the right, mouth between B's legs; hands "
               "holding B's thighs",
               "kneels upright astride A's head on the right of the frame, knees on the surface on either side of it, "
               "facing along A's body, leaning forward a little; hands on A's chest; face toward the camera",
               roles={"A": "the {noun} lying back", "B": "the kneeling {noun}"}, entered=WOMAN),
    # Two men: two at one mouth in every render.
    _placement("hands-and-knees-above-reversed", "one lying back, the other on hands and knees above them, facing the "
               "other way", ("side",),
               "lies on the back along the bottom of the frame, head on the right, mouth between B's legs; hands "
               "holding B's hips",
               "is on hands and knees above A, facing the other way with the head toward the left, knees on either "
               "side of A's head and hands on either side of A's hips, mouth between A's legs",
               roles={"A": "the {noun} lying back", "B": "the {noun} on top"}, entered=WOMAN),
    _placement("standing-face-to-face", "standing face to face, pressed close at the hips", ("side", "three-quarter"),
               "stands on the left of the frame facing B, chest against B's chest, pressed front to front against B; "
               "arms around B's neck; face close to B's face",
               "stands on the right of the frame facing A; hands on A's lower back; face close to A's face",
               entered=WOMAN),
    _placement("lying-on-sides-face-to-face", "both lying on their sides, face to face", ("three-quarter", "above"),
               "lies on the side on the left of the frame, facing B, head on a pillow, top leg over B's hip, pressed "
               "front to front against B; one hand on B's face; face close to B's face",
               "lies on the side on the right of the frame, facing A, head on the same pillow; one hand on A's back; "
               "face close to A's face",
               entered=WOMAN),
    # One foot raised and bent a little forward: leaning back against the other's chest with hands over hands, it
    # rendered as an embrace with the joining hidden between the thighs. A man standing in front: the entering part
    # between his thighs.
    _placement("standing-one-behind", "one standing with one foot raised, the other close behind, both facing the "
               "camera", ("front-low",),
               "stands nearer the camera, facing the camera, feet apart, one foot raised on the edge of a bed or a "
               "chair, leaning forward a little with both hands on the raised knee; face toward the camera",
               "stands close behind A, facing the camera, hips against A's hips, entering A from behind; both "
               "hands on A's hips; face beside A's shoulder, toward the camera",
               roles={"A": "the {noun} in front", "B": "the {noun} behind"}, entered=WOMAN),
    _placement("sitting-one-standing-before", "one sitting upright on a chair, the other standing close in front of "
               "them", ("side", "three-quarter"),
               "sits upright on a chair in the centre of the frame, back against the backrest, knees apart, feet on "
               "the floor, mouth between B's legs; hands on the armrests; face raised toward B",
               "stands close in front of A, a little to the right, facing A; one hand on A's head, the other on the "
               "backrest; face looking down at A",
               roles={"A": "the seated {noun}", "B": "the standing {noun}"}, entered=WOMAN),
    # A man at a chair's edge seen from the side: drawn with a woman's body.
    _placement("sitting-back-legs-raised-standing-between", "one sitting back at a chair's front edge with the legs "
               "raised, the other standing between them", ("three-quarter",),
               "sits back at the front edge of a chair in the centre of the frame, leaning against the backrest, legs "
               "raised and apart; hands on the armrests; face up toward B",
               "stands between A's legs on the right of the frame, facing A, entering A from the front; both hands "
               "holding A's thighs; face looking down at A",
               roles={"A": "the seated {noun}", "B": "the standing {noun}"}, entered=WOMAN),
    # A man held up: the entry unclear in renders.
    _placement("carried-from-behind", "one held up from behind by the other, the knees raised and apart",
               ("front-low", "front"),
               "is held up off the floor in the centre of the frame, back against B's chest, facing the camera, "
               "knees raised and apart; arms reaching back around B's neck; face toward the camera",
               "stands close behind A, facing the camera, holding A up with both arms under A's knees, entering A "
               "from behind; face beside A's head, toward the camera",
               roles={"A": "the {noun} held up", "B": "the {noun} behind"}, entered=WOMAN),
    _placement("head-over-edge-standing", "one lying back with the head over a bed's edge, the other standing at "
               "that edge", ("side",),
               "lies on the back across a bed along the bottom of the frame, head tipped back over the edge on the "
               "left, chin up, mouth between B's legs; hands holding B's thighs",
               "stands on the floor at the bed's edge on the left of the frame, by A's head, facing along A's body; "
               "hands on A's chest; face looking down at A",
               roles={"A": "the {noun} lying back", "B": "the standing {noun}"}, entered=WOMAN),
    # Proven with a man receiving only: seen from beside at mattress level or from above, the one lying across the
    # other's hips showed the act; lying along his back put it too low.
    _placement("prone-side-perpendicular", "one lying face down with a pillow under the hips, the other lying on the "
               "side across them", ("side",),
               "lies face down with a pillow under the hips, legs apart; face turned toward the camera",
               "lies on the side crosswise to A, hips against A's hips, entering A from behind; one hand on A's "
               "lower back; face toward A",
               roles={"A": "the {noun} lying on {his} stomach with a pillow under {his} hips",
                      "B": "the {noun} lying on {his} side across {A:him}"},
               cameras=(_camera("taken from beside the bed at mattress level", MAN),
                        _camera("a high-angle medium shot looking down", MAN)),
               entered=MAN, own={"A": "pressed beneath {him} against the pillow"}),
    _placement("all-fours-before-kneeling", "one on all fours, the other kneeling upright in front of their head",
               ("side",),
               "kneels upright in front of B's head, knees apart; one hand in B's hair; face looking down at B",
               "is on all fours facing A, head at A's hips, mouth between A's legs; eyes raised toward A",
               roles={"B": "the {noun} on all fours", "A": "the {noun} kneeling upright"},
               cameras=(_camera("a medium shot from the side", MAN),), entered=MAN),
    # three people
    _placement("lying-back-two-kneeling-sides", "one lying back, one kneeling upright at their head and one kneeling "
               "upright at their hips on the other side", ("three-quarter", "above"),
               "lies on the back in the centre of the frame, head toward the left, knees apart, mouth between B's "
               "legs; one hand on B's thigh; face turned toward B",
               "kneels upright beside A's head on the left of the frame, facing A; one hand resting on A's chest; "
               "face toward A, visible to the camera",
               "kneels upright beside A's hips on the right of the frame, facing A, one hand between A's legs; a hand "
               "on A's knee; face toward the camera"),
    _placement("kneeling-between-two-standing", "one kneeling upright between the other two, who stand",
               ("front", "three-quarter"),
               "kneels upright on both knees in the centre of the frame, nearer the camera, between B and C, mouth "
               "between B's legs, one hand between C's legs; the other hand on B's thigh; face turned toward B, in "
               "profile to the camera",
               "stands close in front of A, a little to the left, facing A; one hand resting on A's head; face "
               "looking down at A",
               "stands beside A on the right of the frame, facing A; hands at the hips; face toward the camera"),
    _placement("all-fours-kneeling-front-and-behind", "one on all fours, one kneeling in front of them and one "
               "kneeling behind", ("side",),
               "is on all fours in the centre of the frame, head toward the left edge, back level, mouth between B's "
               "legs; head raised toward B",
               "kneels upright in front of A's head on the left of the frame, facing A; hands on A's head; face "
               "toward the camera",
               "kneels upright behind A on the right of the frame, facing A's back, entering A from behind; hands on "
               "A's hips; face toward the camera"),
    _placement("bent-forward-standing-front-and-behind", "one standing bent forward, one standing in front of them "
               "and one close behind", ("side",),
               "stands bent forward at the hips in the centre of the frame, feet apart, head toward the left, mouth "
               "between B's legs; hands on B's thighs; face raised toward B",
               "stands in front of A's head on the left of the frame, facing A; one hand on A's head; face looking "
               "down at A",
               "stands close behind A on the right of the frame, facing A's back, entering A from behind; both hands "
               "on A's hips; face toward the camera"),
    _placement("astride-third-kneeling-beside", "one sitting upright astride a second, who lies back, the third "
               "kneeling upright beside them", ("behind",),
               "sits upright astride B's hips, in the centre of the frame, facing B's head, knees on either side of "
               "B's waist, mouth between C's legs; one hand on B's chest, the other on C's thigh; face turned toward "
               "C",
               "lies on the back beneath A along the bottom of the frame, head on a pillow on the left, entering A "
               "from below; hands on A's hips; face up toward A",
               "kneels upright on the surface on the far side of B, beside A's shoulder and farther from the camera, "
               "facing A; one hand in A's hair; face toward A"),
    _placement("lying-back-kneeling-at-head-and-between", "one lying back, one kneeling upright at their head and one "
               "kneeling upright between their knees", ("side", "three-quarter", "above"),
               "lies on the back in the centre of the frame, head toward the left, knees bent and apart, mouth "
               "between B's legs; hands on B's thighs; face turned up toward B",
               "kneels upright beside A's head on the left of the frame, facing A; one hand on A's chest; face "
               "looking down at A",
               "kneels upright between A's knees on the right of the frame, facing A, entering A from the front; both "
               "hands holding A's thighs; face toward the camera"),
    _placement("kneeling-before-two-sitting", "one kneeling on the floor before the other two, who sit side by side",
               ("front", "three-quarter"),
               "kneels on the floor in the centre of the frame, nearer the camera, between B's knees and facing B, "
               "mouth between B's legs, one hand between C's legs; the other hand on B's knee; eyes raised toward B",
               "sits on the edge of a sofa or a bed on the left, knees apart around A, feet on the floor, facing A; "
               "one hand on A's head; face looking down at A",
               "sits beside B on the right, knees apart, leaning back on one hand, facing A; face toward the camera"),
    _placement("lying-forward-on-another-kneeling-behind", "one lying forward on a second, who lies back, the third "
               "kneeling upright behind them", ("behind-low", "side"),
               "lies forward along B's body in the centre of the frame, knees on either side of B's hips, chest "
               "against B's chest, propped on the forearms; face turned toward the camera",
               "lies on the back beneath A, head on a pillow on the left, knees raised, entering A from below; arms "
               "around A's back; face beside A's face",
               "kneels upright behind A on the right of the frame, between B's knees, entering A from behind; both "
               "hands on A's hips; face looking down at A"),
    _placement("standing-between-two", "one standing between the other two, pressed close in front and behind",
               ("side", "three-quarter"),
               "stands in the centre of the frame between B and C, facing B; arms around B's neck; head turned toward "
               "the camera",
               "stands on the left of the frame facing A, chest against A's chest, pressed front to front against A; "
               "hands on A's waist; face close to A's face",
               "stands close behind A on the right of the frame, chest against A's back, entering A from behind; "
               "hands on A's hips; face beside A's neck"),
    _placement("kneeling-held-by-the-wrists", "one kneeling upright, held by the wrists by the other two, who stand "
               "on either side", ("front", "three-quarter"),
               "kneels upright on both knees in the centre of the frame, nearer the camera, arms held out to either "
               "side, mouth between B's legs; face raised toward B",
               "stands close in front of A, a little to the left, facing A, holding A's nearer wrist with one hand; "
               "the other hand in A's hair; face looking down at A",
               "stands beside A on the right of the frame, facing A, holding A's nearer wrist with one hand; the "
               "other hand on A's shoulder; face toward the camera"),
    _placement("three-lying-on-sides", "all three lying on their sides, one in the middle between the other two",
               ("above", "three-quarter"),
               "lies on the side in the middle of the frame, facing B, head on a pillow; one hand on B's chest; face "
               "close to B's face",
               "lies on the side on the left of the frame, facing A, chest against A's chest, pressed front to front "
               "against A; one hand on A's waist; face close to A's face",
               "lies on the side on the right of the frame, behind A and facing A's back, chest against A's back, "
               "entering A from behind; top arm around A's waist; face over A's shoulder"),
    _placement("sitting-two-standing-at-the-sides", "one sitting upright on a chair, the other two standing close on "
               "either side", ("front", "three-quarter"),
               "sits upright on a chair in the centre of the frame, back against the backrest, knees apart, feet on "
               "the floor, mouth between B's legs; hands on the armrests; face turned toward B",
               "stands close beside A on the left of the frame, facing A, hips at the height of A's face; one hand on "
               "A's head; face looking down at A",
               "stands close beside A on the right of the frame, facing A; one hand on A's shoulder, the other on the "
               "backrest; face toward the camera"),
    _placement("sitting-one-kneeling-between-one-standing-beside", "one sitting on a chair, one kneeling between "
               "their knees and one standing beside them", ("three-quarter", "side"),
               "sits on a chair in the centre of the frame, leaning back, knees apart, feet on the floor, mouth "
               "between C's legs; hands on the armrests; face turned toward C",
               "kneels on the floor between A's knees, nearer the camera, facing A, mouth between A's legs; hands on "
               "A's thighs; eyes raised toward A",
               "stands close beside A on the right of the frame, facing A, hips at the height of A's face; one hand "
               "on A's head; face looking down at A"),
    _placement("sitting-back-legs-raised-standing-between-one-beside", "one sitting back at a chair's front edge with "
               "the legs raised, one standing between them and one standing beside them", ("three-quarter", "side"),
               "sits back at the front edge of a chair in the centre of the frame, leaning against the backrest, legs "
               "raised and apart, mouth between C's legs; hands on the armrests; face turned toward C",
               "stands between A's legs, nearer the camera, facing A, entering A from the front; both hands holding "
               "A's thighs; face looking down at A",
               "stands close beside A on the left of the frame, facing A, hips at the height of A's face; one hand on "
               "A's head; face looking down at A"),
    _placement("sitting-lap-third-standing-beside", "one sitting on a chair, a second astride their lap facing them, "
               "the third standing beside", ("behind", "behind-low"),
               "sits upright on a chair in the centre of the frame, back against the backrest, feet on the floor, "
               "entering B from below; hands on B's hips; face turned toward C",
               "sits astride A's lap facing A, knees on the seat on either side of A's thighs, leaning back; hands "
               "on A's knees behind them; head tipped back",
               "stands close beside A on the right of the frame, facing A; one hand on B's back, the other on A's "
               "shoulder; face toward the camera"),
    _placement("sitting-lap-facing-away-one-kneeling-before", "one sitting on a chair, a second on their lap facing "
               "the camera, the third kneeling in front of them", ("front", "three-quarter"),
               "sits on a chair in the centre of the frame, farther from the camera, leaning back a little, feet on "
               "the floor, entering B from below; hands on B's hips; face beside B's shoulder, toward the camera",
               "sits on A's lap with the back against A's chest, facing the camera, knees apart, feet on the floor "
               "outside A's feet; hands on A's knees; face toward the camera",
               "kneels on the floor in front of B, nearer the camera, facing B, mouth between B's legs; hands on B's "
               "thighs; eyes raised toward B"),
    _placement("sitting-two-kneeling-at-the-knees", "one sitting on a chair, the other two kneeling on the floor at "
               "their knees", ("front", "three-quarter"),
               "sits upright on a chair in the centre of the frame, back against the backrest, knees apart, feet on "
               "the floor; one hand on B's head, the other on C's shoulder; face looking down at B",
               "kneels on the floor between A's knees on the left, nearer the camera, facing A, mouth between A's "
               "legs; hands on A's thighs; eyes raised toward A",
               "kneels on the floor beside A's right knee on the right of the frame, facing A, one hand between A's "
               "legs; a hand on A's thigh; face toward the camera"),
    # four people
    _placement("one-lying-three-kneeling", "one lying back, one kneeling between the knees and two kneeling at the "
               "sides", ("three-quarter", "above"),
               "lies on the back in the centre of the frame, knees bent and apart, mouth between C's legs; arms at "
               "the sides; face up toward the camera",
               "kneels upright between A's knees at the bottom of the frame, facing A, entering A from the front; "
               "both hands on A's thighs; face toward A, visible to the camera",
               "kneels upright at A's side on the left of the frame, beside A's shoulders, facing A; both hands "
               "resting on A; face toward the camera",
               "kneels upright at A's other side on the right of the frame, beside A's waist, facing A; one hand on "
               "A's chest, the other on A's thigh; face toward the camera"),
    _placement("one-kneeling-three-standing", "one kneeling upright in the middle, the other three standing around",
               ("front", "three-quarter"),
               "kneels upright on both knees in the centre of the frame, nearer the camera, mouth between B's legs, "
               "one hand between D's legs; the other hand on B's thigh; face raised toward B",
               "stands close in front of A, a little to the left, facing A; one hand resting on A's head; face "
               "looking down at A",
               "stands behind A, farther from the camera, facing the camera; hands on A's shoulders; face toward the "
               "camera",
               "stands beside A on the right of the frame, facing A; hands at the sides; face toward A, visible to "
               "the camera"),
    _placement("all-fours-front-behind-beside", "one on all fours, one kneeling in front of them, one behind and one "
               "beside", ("side", "three-quarter"),
               "is on all fours in the centre of the frame, head toward the left, back level, mouth between B's legs; "
               "head raised toward B",
               "kneels upright in front of A's head on the left of the frame, facing A; hands on A's head; face "
               "looking down at A",
               "kneels upright behind A on the right of the frame, facing A's back, entering A from behind; hands on "
               "A's hips; face toward the camera",
               "kneels upright beside A's waist, farther from the camera, facing A; one hand on A's back; face toward "
               "the camera"),
    _placement("astride-kneeling-at-head-and-behind", "one sitting upright astride a second, who lies back, one "
               "kneeling at the second's head and one kneeling behind", ("side", "three-quarter"),
               "sits upright astride B's hips, in the centre of the frame, facing B's head and the left of the frame, "
               "knees on either side of B's waist, mouth between C's legs; one hand on C's thigh; face raised toward "
               "C",
               "lies on the back beneath A, head on a pillow on the left, entering A from below; hands on A's hips; "
               "face up toward A",
               "kneels upright beside B's head on the left of the frame, facing A; one hand in A's hair; face looking "
               "down at A",
               "kneels upright behind A on the right of the frame, between B's knees, facing A's back, entering A "
               "from behind; hands on A's waist; face toward the camera"),
    _placement("bent-forward-front-behind-beside", "one standing bent forward, one standing in front of them, one "
               "close behind and one beside", ("side", "three-quarter"),
               "stands bent forward at the hips in the centre of the frame, feet apart, head toward the left, mouth "
               "between B's legs; hands on B's thighs; face raised toward B",
               "stands in front of A's head on the left of the frame, facing A; one hand on A's head; face looking "
               "down at A",
               "stands close behind A on the right of the frame, facing A's back, entering A from behind; both hands "
               "on A's hips; face toward the camera",
               "stands beside A's waist, farther from the camera, facing A; one hand on A's back; face toward the "
               "camera"),
    _placement("lying-forward-kneeling-behind-and-at-head", "one lying forward on a second, who lies back, one "
               "kneeling upright behind them and one at their heads", ("side",),
               "lies forward along B's body in the centre of the frame, knees on either side of B's hips, propped on "
               "both hands, mouth between D's legs; face raised toward D",
               "lies on the back beneath A, head on a pillow on the left, knees raised, entering A from below; arms "
               "around A's back; face beside A's chest",
               "kneels upright behind A on the right of the frame, between B's knees, entering A from behind; both "
               "hands on A's hips; face toward the camera",
               "kneels upright beyond B's head on the left of the frame, facing A; one hand in A's hair; face looking "
               "down at A"),
    _placement("edge-standing-two-kneeling-at-head", "one lying back at the edge of a bed, one standing at the edge "
               "and two kneeling on the bed at their head", ("three-quarter", "above"),
               "lies on the back on a bed in the centre of the frame, hips at the bed's edge on the right, knees "
               "raised and apart, mouth between C's legs, mouth between D's legs; hands on C's and D's thighs; face "
               "up toward C",
               "stands on the floor at the bed's edge on the right of the frame, between A's knees, facing A, "
               "entering A from the front; both hands holding A's thighs; face looking down at A",
               "kneels upright on the bed beside A's head on the left of the frame, nearer the camera, facing A; one "
               "hand on A's chest; face looking down at A",
               "kneels upright on the bed beside A's head, farther from the camera, facing A; one hand in A's hair; "
               "face toward the camera"),
    _placement("sitting-three-standing-around", "one sitting upright on a chair, the other three standing close "
               "around them", ("front", "three-quarter"),
               "sits upright on a chair in the centre of the frame, back against the backrest, knees apart, feet on "
               "the floor, mouth between B's legs; hands on the armrests; face raised toward B",
               "stands close in front of A, a little to the left, facing A; one hand on A's head; face looking down "
               "at A",
               "stands close beside A on the right of the frame, facing A, hips at the height of A's face; one hand "
               "on A's shoulder; face toward the camera",
               "stands behind the chair, farther from the camera, facing the camera; both hands on A's shoulders; "
               "face toward the camera"),
    _placement("sitting-one-kneeling-two-standing", "one sitting on a chair, one kneeling between their knees and two "
               "standing on either side", ("three-quarter", "front"),
               "sits on a chair in the centre of the frame, leaning back, knees apart, feet on the floor, mouth "
               "between C's legs; hands on the armrests; face turned toward C",
               "kneels on the floor between A's knees, nearer the camera, facing A, mouth between A's legs; hands on "
               "A's thighs; eyes raised toward A",
               "stands close beside A on the left of the frame, facing A, hips at the height of A's face; one hand on "
               "A's head; face looking down at A",
               "stands close beside A on the right of the frame, facing A; one hand on A's chest; face toward the "
               "camera"),
    _placement("sitting-back-legs-raised-standing-between-two-beside", "one sitting back at a chair's front edge with "
               "the legs raised, one standing between them and two standing on either side", ("three-quarter", "front"),
               "sits back at the front edge of a chair in the centre of the frame, leaning against the backrest, legs "
               "raised and apart, mouth between C's legs; hands on the armrests; face turned toward C",
               "stands between A's legs, nearer the camera, facing A, entering A from the front; both hands holding "
               "A's thighs; face looking down at A",
               "stands close beside A on the left of the frame, facing A, hips at the height of A's face; one hand on "
               "A's head; face looking down at A",
               "stands close beside A on the right of the frame, facing A; one hand on A's chest; face toward the "
               "camera"),
    _placement("sitting-lap-kneeling-before-standing-beside", "one sitting on a chair, a second on their lap facing "
               "the camera, a third kneeling in front of them and a fourth standing beside", ("front", "three-quarter"),
               "sits on a chair in the centre of the frame, farther from the camera, leaning back a little, feet on "
               "the floor, entering B from below; hands on B's hips; face beside B's shoulder, toward the camera",
               "sits on A's lap with the back against A's chest, facing the camera, knees apart, feet on the floor "
               "outside A's feet, mouth between D's legs; hands on A's knees",
               "kneels on the floor in front of B, nearer the camera, facing B, one hand between B's legs; a hand on "
               "B's knee; face toward the camera",
               "stands close beside A and B on the right of the frame, facing B, hips at the height of B's face; one "
               "hand on B's head; face looking down at B"),
)
# How deep the mouth goes, one per image of a placement by mouth.
MOUTH_DEPTHS = ("just the tip", "about half", "all the way to the base")


# Where one person's body meets another's in a placement text ("entering A from behind"): dealt apart from the
# positions.
MEETING = re.compile(r"(?:,|;| and) (entering [A-D] (?:from behind|from the front|from below)|pressed "
                     r"front to front against [A-D]|(?:mouth|one hand) between [A-D]'s legs)(?=[,;]|$)")
_RECEIVER = re.compile(r"(?:entering|against) ([A-D])\b|between ([A-D])'s legs")


def receivers(entry):
    """The letters a placement's act is done to: the one entered, the one pressed against, and the one whose legs a
    mouth or a hand is between."""
    return {found[1] or found[2] for letter in LETTERS[:entry["people"]] for meeting in MEETING.finditer(entry[letter])
            if (found := _RECEIVER.search(meeting[1]))}


def fits(entry, cast, genders):
    """Whether a placement is proven for the people cast in it ({letter: label}): everyone receiving its act has a
    gender its "entered" lists, or none known yet. genders: {label: gender}."""
    allowed = entry.get("entered")
    return not allowed or all(genders.get(cast[letter]) in (*allowed, None, "") for letter in receivers(entry))


def could_fit(entry, labels, genders):
    """Whether some casting of labels in a placement of their size fits it (fits): what a pick may be offered."""
    return entry["people"] != len(labels) or any(fits(entry, dict(zip(LETTERS, order)), genders)
                                                 for order in permutations(labels))


_WORDS = {"male": {"noun": "man", "he": "he", "his": "his", "him": "him"},
          "female": {"noun": "woman", "he": "she", "his": "her", "him": "her"}}
_ANYONE = {"noun": "person", "he": "they", "his": "their", "him": "them"}
_SLOT = re.compile(r"\{(?:([A-D]):)?(noun|he|his|him)\}|\{([A-D])\}")


def worded(text, letter, genders, roles=None):
    """text with its gender slots filled: {noun}, {he}, {his}, {him} by the gender of letter, or of the letter they
    name ({A:his}); {A} by that letter's role, filled the same way (else the letter itself). genders: {letter:
    gender}; roles: {letter: role}. The only thing gender changes in a placement's words."""
    def fill(found):
        if found[3]:
            return worded(roles[found[3]], found[3], genders) if found[3] in (roles or {}) else found[3]
        return _WORDS.get(genders.get(found[1] or letter), _ANYONE)[found[2]]
    return _SLOT.sub(fill, text)
