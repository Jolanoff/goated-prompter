"""What code deals to each image of a Krea 2 set: Krea 2's own settings. Each list is dealt so every choice is used
once before any repeats (dataset.krea_scenes); the idea's words win over a dealt choice."""


# The kind of photo, said in the prompt's opening words (Krea weighs the opening most), each with the finish its photo
# has: how it looks and what is sharp or soft. The references end on their own kind's finish (grain and halation for a
# film still, flat exposure for a flash shot, depth of field); live sets given one phone-photo ending wrote it after
# every kind of photo, fine-art and film ones too.
CAPTURES = {
    "a casual smartphone photo": "real phone photo quality, everything in the frame in focus, natural skin texture",
    "a candid iPhone snapshot": "slightly uneven phone exposure, fine digital noise, the whole frame in focus",
    "an amateur phone photo taken with direct flash": "flat documentary flash exposure, a hard shadow behind the "
                                                      "bodies, everything sharp",
    "a photorealistic glamour photograph on an 85mm lens at f/2": "the face and body sharp, the background softly "
                                                                  "blurred, glossy highlights on the skin",
    "a candid 35mm film photograph": "visible film grain, slightly faded colour, the people sharp and the far "
                                     "background soft",
    "a soft natural-light portrait photograph on a 50mm lens at f/1.8": "a shallow depth of field, the eyes sharp and "
                                                                        "the background melting into soft blur",
    "a raw unedited smartphone snapshot": "the raw unedited look of a phone snapshot, slight grain noise, imperfect "
                                          "framing",
    "a candid fine art photograph": "rich contrast and deep soft shadows, the skin sharp down to its pores, the "
                                    "background soft",
    "a cinematic film still on a 50mm lens at f/1.8": "fine film grain, mild halation around the highlights, the face "
                                                      "sharp and the background soft",
    "a nostalgic instant-film snapshot": "the soft contrast and creamy colour of instant film, a faint vignette, "
                                         "gentle overexposure",
    # Held at arm's length: a live set wrote a mirror on an open field, even when told to use one only where the place
    # has one.
    "a smartphone selfie held at arm's length": "real phone photo quality, the slight stretch of a wide phone lens, "
                                                "natural skin texture",
    "a first-person phone photo looking down at the person": "real phone photo quality, a slight wide-angle stretch "
                                                             "near the frame's edges, natural skin texture"}
ONE_PERSON_CAPTURES = tuple(CAPTURES)[-2:]
# Captures that fix another choice: a live set wrote a first-person photo "looking down" from a low angle, and a
# direct-flash photo under overcast light.
CAPTURE_FIXES = {"a smartphone selfie held at arm's length": {"height": "slightly above"},
                 "a first-person phone photo looking down at the person": {"height": "a high angle"},
                 "an amateur phone photo taken with direct flash": {"light": "harsh direct on-camera phone flash"}}
# The camera's distance, height and side, dealt separately so a set mixes them ("a close shot from a low angle,
# three-quarter from behind").
DISTANCES = ("a close shot", "a medium shot from the thighs up", "a full-body shot", "a close three-quarter body shot")
HEIGHTS = ("a low angle", "eye level", "slightly above", "an extreme low angle near the floor", "a high angle")
SIDES = ("from the front", "three-quarter from the front", "from the side", "three-quarter from behind", "from behind")
# One physically complete position per image (the main person's with two or more): what holds the weight and how the
# body is set; the idea's act happens in it.
POSES = ("standing upright, weight on one leg", "standing, the upper body turned at the waist",
         "bending forward at the waist with straight legs", "kneeling upright", "kneeling and leaning forward on the elbows",
         "on all fours", "squatting with the knees apart", "sitting with the knees drawn up",
         "sitting with the legs stretched out, leaning back on the hands", "lying on the back", "lying on one side",
         "lying face down, propped on the forearms", "lying face down with the hips raised")
# Positions whose back rests on something: seen from behind, a live prompt had a man lying on his back look back over
# his shoulder. A side from behind dealt to one of them is seen from the matching side in front.
BACK_RESTING = ("sitting with the knees drawn up", "sitting with the legs stretched out, leaning back on the hands",
                "lying on the back")
FRONT_OF = {"three-quarter from behind": "three-quarter from the front", "from behind": "from the front"}
# How the other people of an image are framed around the main person (the strongest multi-person references).
# A first-person view is one partner's eyes (CAMERA_PERSON): a live duo given it as a framing alone said "from my
# eyes" and still described both people in full.
FIRST_PERSON = "a first-person point of view through one person's eyes"
FACES_SEEN, FACES_OUT = ("every person fully in the frame, each face visible",
                         "the main person in full, the others' faces out of the frame and their bodies in it")
FRAMINGS = (FACES_SEEN, "the main person in full, the others only partly in the frame, cut by its edge", FIRST_PERSON,
            FACES_OUT)
CAMERA_PERSON = ("the camera: the image is seen through this person's eyes, so only their hands, arms and the front of "
                 "their body below the chest are in the frame, reaching in from its bottom edge; never their face, hair "
                 "or age")
# Each person's own variety: an adult age, a build, how they are dressed and a colour for it. The idea's words win.
AGES = tuple(range(20, 31))
BUILDS = ("slim", "lean", "athletic", "toned", "slender", "stocky", "muscular", "soft", "petite",
          "broad-shouldered", "heavyset", "average")
# How dressed a person is, never which garments: the writer dresses them in what this place and idea call for. Garment
# kinds dealt here (swimwear, sportswear) landed in places they do not belong.
SAFE_CLOTHING = ("a casual outfit", "a sporty outfit", "a relaxed, comfortable outfit", "a smart outfit",
                 "a light summer outfit", "a layered outfit", "streetwear", "a dressy outfit")
NOTHING = "wearing nothing at all"  # no colour to wear
# The adult states that leave the body bare below the waist. Someone whose body below the waist takes part in the act
# wears one of these: a live set kept "underwear on" on a man being entered.
BARE_BELOW = (NOTHING, "nothing but socks or stockings", "only a top, bare below the waist",
              "underwear pulled down around the thighs", "an open shirt or jacket over a bare body",
              "underwear pulled to one side")
ADULT_CLOTHING = (*BARE_BELOW, "a top pushed up to the chest, underwear on", "a full outfit pushed open or aside")
# A clothing state said for men: live writers put a man in the stockings of "socks or stockings".
FOR_MEN = {"nothing but socks or stockings": "nothing but socks"}
COLOURS = ("black", "white", "red", "navy", "pastel pink", "grey", "olive green", "burgundy", "sky blue", "beige",
           "yellow", "lavender")
# What the light does, not which lamp gives it: the writer takes a source the image's place has. Sources dealt here
# put indoor and neon light on an open field in a live set.
LIGHTS = ("bright, even daylight", "harsh direct on-camera phone flash", "warm, low light from one side in a dim space",
          "golden, low sunlight from one side", "soft overcast light with almost no shadows",
          "dappled light broken up by leaves or blinds", "bright light from overhead", "coloured neon light with deep "
          "shadows between", "soft side light from one direction", "very warm, flickering low light",
          "a bright rim light from behind, outlining the body's edges against a darker background",
          "low-key light from one source high to one side, deep shadows across the body",
          "night light: one warm pool of light and cool shadows around it")
# Which part of the place the background shows: with a place the idea fixes, a live set named the same two things of
# it behind all ten images. Only where, never what: a copy must read as the prompt's own words (a live writer copied
# "in the far side of the place"), and listed examples were written as things of the place (a ceiling and branches in
# a bathroom, a doorway on an open field), and "above them" was copied as it was (a tub "seen above them").
BACKGROUNDS = ("close behind them", "at the far end, small in the distance", "on the ground around them",
               "at one side of the frame", "beside them")
# Each person's natural skin detail: the references name one (tan lines, freckles, fine body hair, small blemishes)
# where live sets gave only a skin colour.
SKIN_DETAILS = ("freckles across the nose and shoulders", "faint tan lines", "fine light hair on the arms",
                "a few small moles", "visible pores and a light flush on the cheeks", "a few small blemishes on the cheeks",
                "smooth skin with a soft natural sheen", "a light scatter of freckles", "a light dusting of body hair",
                "a small faded scar", "sun-warmed shoulders", "faint marks from a waistband")
EXPRESSIONS = ("a proud smile", "a shy look with flushed cheeks", "a playful grin", "a smug raised eyebrow",
               "a calm neutral gaze", "a soft inviting smile", "an open-mouthed laugh", "a sulky pout",
               "a focused look", "a teasing smirk", "parted lips and half-closed eyes", "a surprised look")
# Adult sets: faces that belong to someone in the middle of the act. Dealt from the list above, live sets gave people
# mid-act a calm neutral gaze, a surprised look or a sulky pout.
ADULT_EXPRESSIONS = ("parted lips and half-closed eyes", "a flushed, open-mouthed look", "a teasing smirk",
                     "a playful grin", "eyes closed and the head tipped back", "biting the lower lip",
                     "a heavy-lidded gaze at the camera", "a soft smile and flushed cheeks",
                     "brows drawn together and the mouth open", "a confident look straight at the camera",
                     "a breathless laugh", "a shy smile with flushed cheeks")
# A face whose mouth is part of the act shows what it feels with the eyes and brows alone.
BUSY_MOUTH_EXPRESSIONS = ("eyes raised to the camera", "eyes half-closed", "eyes closed",
                          "a heavy-lidded gaze at the camera", "brows raised and eyes on the camera",
                          "eyes glancing up, brows drawn together", "flushed cheeks and half-closed eyes",
                          "wide eyes looking up")
