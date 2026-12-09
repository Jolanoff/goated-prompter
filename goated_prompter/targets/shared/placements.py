"""Whole-body placements for two to four people: where each one is in the frame, what holds their weight, which way
they face, what their hands do and, as a directed act in neutral words, where their bodies meet. Shared by every
target: the bodies of a placement are known to fit together, whatever model the prompt is written for.
"""

import re

MOST_PEOPLE = 4
# How the two to four people of an adult image are placed: whole placements whose bodies are known to fit together,
# chosen for the idea's act by one short call (pick_placements) and dealt by code. A position dealt to the main person
# alone (POSES) left the partners to the writer, and live sets put a partner against the back of someone lying on it or
# beneath someone lying face down. Each person's text says where they are in the frame, what holds their weight, which
# way they face, what their hands do and, as a directed act in neutral words, where their body meets another's
# ("entering A from behind", "entering B from below" said by the one beneath). Live writers given only where bodies
# touch copied it word for word and left the act out, and given "astride" alone had the one on top do the entering.
# The letters are the people until the pick says who is who.
# views: the camera sides that show the placement's contacts.
LETTERS = ("A", "B", "C", "D")
VIEWS = {"front": "from the front", "three-quarter": "three-quarter from the front", "side": "from the side",
         "above": "from directly above"}


def _placement(key, name, views, *people):
    return {"id": key, "name": name, "views": views, "people": len(people), **dict(zip(LETTERS, people))}



PLACEMENTS = (
    # two people
    _placement("lying-back-kneeling-between", "one lying back with the knees apart, the other kneeling upright "
               "between them", ("side", "three-quarter"),
               "lies on the back on the left of the frame, head and shoulders on a pillow, knees bent and apart, feet "
               "flat on the surface; arms above the head; face toward B",
               "kneels upright between A's knees on the right of the frame, facing A, entering A from the front; both "
               "hands holding A's thighs; face toward A, in profile to the camera"),
    _placement("astride-upright", "one sitting upright astride the other, who lies back", ("side", "three-quarter"),
               "lies on the back along the bottom of the frame, head on a pillow on the left, entering B from below; "
               "hands on B's hips; face up toward B",
               "sits upright astride A's hips, facing A's head, knees on the surface on either side of A's waist; "
               "hands flat on A's chest; face toward the camera"),
    _placement("astride-facing-away", "one sitting upright astride the other, who lies back, facing their feet",
               ("side", "three-quarter"),
               "lies on the back along the bottom of the frame, head on a pillow on the left, entering B from below; "
               "hands on B's hips; face up toward B",
               "sits upright astride A's hips, facing A's feet and the right of the frame, knees on the surface on "
               "either side of A's hips; hands on A's knees; head turned toward the camera"),
    _placement("lying-back-other-above", "one lying back, the other lying over them face to face",
               ("side", "three-quarter"),
               # Upper bodies apart and no arms around each other: with chests close and arms around the back, the
               # images showed an embrace with the act hidden.
               "lies on the back along the bottom of the frame, head on a pillow on the left, knees raised wide apart "
               "on either side of B's hips; hands on B's forearms; face up toward B",
               "lies over A between A's knees, propped high on straightened arms on either side of A's chest, upper "
               "body raised away from A's, hips against A's hips, entering A from the front; face looking down at A"),
    _placement("all-fours-kneeling-behind", "one on all fours, the other kneeling upright behind", ("side",),
               "is on all fours on the left of the frame, hands and knees on the surface, back level, head toward the "
               "left edge; head turned back toward the camera",
               "kneels upright behind A on the right of the frame, knees between A's knees, facing A's back, entering "
               "A from behind; both hands on A's hips; face toward the camera"),
    _placement("chest-down-kneeling-behind", "one kneeling with the chest down and the hips raised, the other "
               "kneeling upright behind", ("side", "three-quarter"),
               "kneels on the left of the frame with the chest and one cheek on the surface, hips raised, arms "
               "stretched forward; face turned toward the camera",
               "kneels upright behind A on the right of the frame, knees between A's knees, facing A's back, entering "
               "A from behind; both hands on A's hips; face looking down at A"),
    _placement("bent-forward-standing-behind", "one bent forward with the forearms on a surface, the other standing "
               "close behind", ("side", "three-quarter"),
               "stands bent forward at the hips on the left of the frame, forearms resting on a surface edge at hip "
               "height, feet apart; head turned toward the camera",
               "stands close behind A on the right of the frame, facing A's back, entering A from behind; both hands "
               "on A's hips; face toward the camera"),
    _placement("against-the-wall-behind", "one facing a wall with the hands flat on it, the other close behind",
               ("side", "three-quarter"),
               # Hips back and upper bodies apart: chest against back with hands over hands rendered as an embrace.
               "stands facing a wall on the left of the frame, bent a little forward at the hips with the back arched, "
               "palms flat on the wall at shoulder height, feet apart; head turned toward the camera",
               "stands close behind A, hips against A's hips, upper body upright and apart from A's back, entering A "
               "from behind; both hands on A's hips; face toward the camera"),
    _placement("lying-face-down-other-along-back", "one lying face down, the other lying along their back",
               ("side", "three-quarter"),
               "lies face down along the bottom of the frame, legs together, arms folded under the head; face turned "
               "to the side toward the camera",
               # Raised on straight arms: lying flat along the back, the one behind was hidden by the one below.
               "lies along A's back, propped up on straightened arms on either side of A's shoulders, chest raised "
               "above A's back, hips low against A's hips, entering A from behind; face toward the camera"),
    _placement("lying-on-sides-one-behind", "both lying on their sides, one close behind the other",
               ("front", "three-quarter"),
               "lies on the side nearer the camera, facing the camera, head on a pillow on the left, top knee drawn "
               "forward; one hand over B's hand at A's waist; face toward the camera",
               "lies on the side behind A, facing A's back, chest against A's back, entering A from behind; top arm "
               "around A's waist; face over A's shoulder, toward the camera"),
    _placement("lap-face-to-face", "one sitting astride the lap of the other, who sits, face to face",
               ("side", "three-quarter"),
               "sits on the edge of a bed or a chair in the centre of the frame, feet on the floor, entering B from "
               "below; hands on B's hips; face up toward B",
               "sits astride A's lap facing A, knees on the seat on either side of A's thighs, leaning back; hands on "
               "A's knees behind them; head tipped back"),
    # Leaning back, not arms around the neck and faces together: rendered that way it was an embrace in three of
    # three live sets, the joining hidden between the bodies.
    _placement("lap-facing-the-camera", "one sitting on the lap of the other, who sits behind them, both facing the "
               "camera", ("front", "three-quarter"),
               "sits on the edge of a bed or a chair, farther from the camera, feet on the floor, leaning back a "
               "little, entering B from below; hands on B's thighs; face beside B's shoulder, toward the camera",
               # Knees wide over the other's thighs: with the feet together on the floor, the images showed someone
               # sitting on a lap and nothing more.
               "sits on A's lap facing the camera, leaning back against A's chest, knees wide apart with the legs over "
               "the outside of A's thighs, feet on the floor; hands on A's knees; face toward the camera"),
    _placement("edge-legs-raised-standing", "one lying back at the edge of a raised surface with the legs raised, the "
               "other standing at the edge", ("side", "three-quarter"),
               "lies on the back on a bed or a table on the left of the frame, hips at its edge, legs raised and "
               "resting against B's shoulders; hands gripping the surface; face up toward B",
               "stands on the floor at the edge on the right of the frame, between A's legs, facing A, entering A "
               "from the front; both hands holding A's thighs; face looking down at A"),
    _placement("kneeling-close-before-standing", "one kneeling upright close in front of the other, who stands",
               ("side", "three-quarter"),
               "stands on the right of the frame facing B, feet apart; one hand resting on B's head, the other at the "
               "side; face looking down at B",
               "kneels upright on both knees on the left of the frame, close in front of A's hips and facing A, mouth "
               "between A's legs; both hands on A's thighs; face toward A, in profile to the camera"),
    _placement("sitting-edge-kneeling-between", "one sitting on an edge with the knees apart, the other kneeling on "
               "the floor between them", ("side", "three-quarter"),
               "sits on the edge of a bed or a sofa on the right of the frame, knees apart, feet on the floor, "
               "leaning back on both hands; face looking down at B",
               "kneels on the floor between A's knees on the left of the frame, facing A, mouth between A's legs; "
               "both hands on A's thighs; eyes raised toward A"),
    _placement("lying-back-other-lying-between", "one lying back with the knees apart, the other lying on the front "
               "between them", ("side", "three-quarter", "above"),
               "lies on the back on the left of the frame, head on a pillow, knees bent and apart; one hand in B's "
               "hair; face toward B",
               "lies on the front between A's knees on the right of the frame, propped on both forearms, mouth "
               "between A's legs; hands on A's thighs; eyes raised toward A"),
    _placement("kneeling-astride-head", "one lying back, the other kneeling upright astride their head",
               ("side", "three-quarter"),
               "lies on the back along the bottom of the frame, head on the right, mouth between B's legs; hands "
               "holding B's thighs",
               "kneels upright astride A's head on the right of the frame, knees on the surface on either side of it, "
               "facing along A's body, leaning forward a little; hands on A's chest; face toward the camera"),
    _placement("hands-and-knees-above-reversed", "one lying back, the other on hands and knees above them, facing the "
               "other way", ("side",),
               "lies on the back along the bottom of the frame, head on the right, mouth between B's legs; hands "
               "holding B's hips",
               "is on hands and knees above A, facing the other way with the head toward the left, knees on either "
               "side of A's head and hands on either side of A's hips, mouth between A's legs"),
    _placement("held-up-against-a-wall", "one held up against a wall by the other, legs around their waist",
               ("side", "three-quarter"),
               "is held up with the back against a wall on the left of the frame, legs wrapped around B's waist, arms "
               "around B's neck; face close to B's face",
               "stands on the floor facing A and the wall, holding A up with both hands under A's thighs, entering A "
               "from the front; face close to A's face"),
    _placement("standing-face-to-face", "standing face to face, pressed close at the hips", ("side", "three-quarter"),
               "stands on the left of the frame facing B, chest against B's chest, pressed front to front against B; "
               "arms around B's neck; face close to B's face",
               "stands on the right of the frame facing A; hands on A's lower back; face close to A's face"),
    _placement("lying-on-sides-face-to-face", "both lying on their sides, face to face", ("three-quarter", "above"),
               "lies on the side on the left of the frame, facing B, head on a pillow, top leg over B's hip, pressed "
               "front to front against B; one hand on B's face; face close to B's face",
               "lies on the side on the right of the frame, facing A, head on the same pillow; one hand on A's back; "
               "face close to A's face"),
    _placement("standing-one-behind", "one standing close behind the other, arms around their waist",
               ("front", "three-quarter"),
               "stands nearer the camera, facing the camera, leaning back against B's chest; hands over B's hands at "
               "A's waist; head tilted back on B's shoulder",
               "stands close behind A, facing the camera, arms around A's waist, entering A from behind; face against "
               "A's neck"),
    _placement("sitting-one-standing-before", "one sitting upright on a chair, the other standing close in front of "
               "them", ("side", "three-quarter"),
               "sits upright on a chair in the centre of the frame, back against the backrest, knees apart, feet on "
               "the floor, mouth between B's legs; hands on the armrests; face raised toward B",
               "stands close in front of A, a little to the right, facing A; one hand on A's head, the other on the "
               "backrest; face looking down at A"),
    _placement("sitting-back-legs-raised-standing-between", "one sitting back at a chair's front edge with the legs "
               "raised, the other standing between them", ("side", "three-quarter"),
               "sits back at the front edge of a chair in the centre of the frame, leaning against the backrest, legs "
               "raised and apart; hands on the armrests; face up toward B",
               "stands between A's legs on the right of the frame, facing A, entering A from the front; both hands "
               "holding A's thighs; face looking down at A"),
    _placement("carried-from-behind", "one held up from behind by the other, the knees raised and apart",
               ("front", "three-quarter"),
               "is held up off the floor in the centre of the frame, back against B's chest, facing the camera, "
               "knees raised and apart; arms reaching back around B's neck; face toward the camera",
               "stands close behind A, facing the camera, holding A up with both arms under A's knees, entering A "
               "from behind; face beside A's head, toward the camera"),
    _placement("standing-one-leg-raised", "standing face to face, one with a leg raised and held by the other",
               ("side", "three-quarter"),
               "stands with the back against a wall on the left of the frame, facing B, one leg raised and held at "
               "the knee by B; arms around B's neck; face close to B's face",
               "stands facing A on the right of the frame, one hand holding A's raised knee, the other on A's waist, "
               "entering A from the front; face close to A's face"),
    _placement("head-over-edge-standing", "one lying back with the head over a bed's edge, the other standing at "
               "that edge", ("side",),
               "lies on the back across a bed along the bottom of the frame, head tipped back over the edge on the "
               "left, chin up, mouth between B's legs; hands holding B's thighs",
               "stands on the floor at the bed's edge on the left of the frame, by A's head, facing along A's body; "
               "hands on A's chest; face looking down at A"),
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
               "kneeling upright beside them", ("side", "three-quarter"),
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
               "kneeling upright behind them", ("side", "three-quarter"),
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
               "the third standing beside", ("side", "three-quarter"),
               "sits upright on a chair in the centre of the frame, back against the backrest, feet on the floor, "
               "entering B from below; hands on B's hips; face turned toward C",
               "sits astride A's lap facing A, knees on the seat on either side of A's thighs; arms around A's neck; "
               "face close to A's face",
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
# Where one person's body meets another's in a placement text ("entering A from behind"): dealt apart from the
# positions.
MEETING = re.compile(r"(?:,|;| and) (entering [A-D] (?:from behind|from the front|from below)|pressed "
                     r"front to front against [A-D]|(?:mouth|one hand) between [A-D]'s legs)(?=[,;]|$)")
