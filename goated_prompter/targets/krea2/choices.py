"""What code deals to each image of a Krea 2 set: Krea 2's own settings. Each list is dealt so every choice is used
once before any repeats (dataset.krea_scenes); the idea's words win over a dealt choice."""


# The kind of photo, said in the prompt's opening words (Krea weighs the opening most), each with the finish its photo
# has: how it looks and what is sharp or soft. The references end on their own kind's finish (grain and halation for a
# film still, flat exposure for a flash shot, depth of field); live sets given one phone-photo ending wrote it after
# every kind of photo, fine-art and film ones too.
CAPTURES = {
    "a casual smartphone photo": "real phone photo quality, everything in focus, natural skin texture",
    "a candid iPhone snapshot": "slightly uneven phone exposure, fine digital noise, the whole picture in focus",
    "an amateur phone photo taken with direct flash": "flat documentary flash exposure, a hard shadow behind the "
                                                      "bodies, everything sharp",
    "a photorealistic glamour photograph on an 85mm lens at f/2": "the face and body sharp, the background softly "
                                                                  "blurred, glossy highlights on the skin",
    "a candid 35mm film photograph": "visible film grain, slightly faded colour, the people sharp and the far "
                                     "background soft",
    "a soft natural-light portrait photograph on a 50mm lens at f/1.8": "a shallow depth of field, the eyes sharp and "
                                                                        "the background melting into soft blur",
    "a raw unedited smartphone snapshot": "the raw unedited look of a phone snapshot, slight grain noise, a slightly "
                                          "off-centre composition",
    "a candid fine art photograph": "rich contrast and deep soft shadows, the skin sharp down to its pores, the "
                                    "background soft",
    "a cinematic film still on a 50mm lens at f/1.8": "fine film grain, mild halation around the highlights, the face "
                                                      "sharp and the background soft",
    # Not instant film: its images came with the white border of the print around them.
    "a nostalgic expired-film snapshot": "the soft contrast and creamy colour of expired film, a faint vignette, "
                                         "gentle overexposure",
    # Held at arm's length: a live set wrote a mirror on an open field, even when told to use one only where the place
    # has one.
    "a smartphone selfie held at arm's length": "real phone photo quality, the slight stretch of a wide phone lens, "
                                                "natural skin texture",
    "a first-person phone photo looking down at the person": "real phone photo quality, a slight wide-angle stretch, "
                                                             "natural skin texture"}
ONE_PERSON_CAPTURES = tuple(CAPTURES)[-2:]
# Captures that fix another choice: a live set wrote a first-person photo "looking down" from a low angle, and a
# direct-flash photo under overcast light.
CAPTURE_FIXES = {"a smartphone selfie held at arm's length": {"height": "slightly above"},
                 "a first-person phone photo looking down at the person": {"height": "a high angle"},
                 "an amateur phone photo taken with direct flash": {"light": "harsh direct on-camera phone flash"}}
# The camera's distance, height and side, dealt separately so a set mixes them ("a close shot from a low angle,
# three-quarter from behind").
DISTANCES = ("a close shot", "a medium shot from the thighs up", "a full-body shot", "a close three-quarter body shot")
# Two or more people are shot closer, cut by the frame where they reach past it: Krea 2 draws distant shots poorly, and
# the owner's sets of whole bodies fitted into the frame came out stiffly posed.
GROUP_DISTANCES = ("a close shot", "a medium shot from the thighs up", "a medium shot from the knees up",
                   "a close three-quarter body shot")
HEIGHTS = ("a low angle", "eye level", "slightly above", "an extreme low angle near the floor", "a high angle")
# The heights a placed pair or group is shot from: from near the floor two bodies lying together rendered as one knot of
# limbs, and from a high angle a pair from behind came out standing side by side (the owner's images).
PLACED_HEIGHTS = ("eye level", "slightly above", "a low angle")
# A placement in which someone lies is seen from above: from eye level, rendered missionary came out as reclining in a
# chair and a pair lying one on the other as two men side by side (the references: "high angle looking down for lying").
LYING_HEIGHTS = ("slightly above", "a high angle")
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
# How much of the other people of an image the camera sees (the strongest multi-person references show one main
# person in full and the partners as far as they are seen). The writer never gets a framing text: each partner gets
# the parts the camera sees of them to "describe" (SEEN), and a prompt names only those parts; a field called "seen"
# came back as "his hips and legs seen". The owner's rule: a prompt names what is in the
# picture and never the frame or what is outside it; framing texts ("the others' heads out of it", "reaching in from
# its bottom edge") were copied into prompts word for word. None cuts a partner off at the body that meets the main
# person (the owner's sets showed a body part with no body joined to it).
# A first-person view is one partner's eyes (CAMERA_PERSON): a live duo given it as a framing alone said "from my
# eyes" and still described both people in full.
FIRST_PERSON = "a first-person point of view through one person's eyes"
FACES_SEEN, FACES_OUT = "every face seen", "the main person's face seen, the others' bodies only"
FRAMINGS = (FACES_SEEN, FIRST_PERSON, FACES_OUT)
# Body parts by name, nothing about where the seeing stops: "body from the shoulders down" came back as "his body seen
# from the shoulders down".
SEEN = {FACES_SEEN: "face, hair and body", FACES_OUT: "shoulders, chest, arms, hips and legs",
        FIRST_PERSON: "face, hair and body"}
CAMERA_PERSON = "the camera: the image is seen through this person's eyes"
CAMERA_SEEN = "hands, forearms, stomach and thighs"
# Each person's own variety: an adult age, a build, how they are dressed and a colour for it. The idea's words win.
AGES = tuple(range(20, 31))
BUILDS = ("slim", "lean", "athletic", "toned", "slender", "stocky", "muscular", "soft", "petite",
          "broad-shouldered", "heavyset", "average")
# How dressed a person is, never which garments: the writer dresses them in what this place and idea call for. Garment
# kinds dealt here (swimwear, sportswear) landed in places they do not belong.
SAFE_CLOTHING = ("a casual outfit", "a sporty outfit", "a relaxed, comfortable outfit", "a smart outfit",
                 "a light summer outfit", "a layered outfit", "streetwear", "a dressy outfit")
# No colour to wear. The owner's word; "wearing nothing at all" came back as a sentence of its own for every person.
NOTHING = "naked"
# The adult states that leave the body bare below the waist. Someone whose body below the waist takes part in the act
# wears one of these: a live set kept "underwear on" on a man being entered.
BARE_BELOW = (NOTHING, "nothing but socks or stockings", "only a top, bare below the waist",
              "underwear pulled down around the thighs", "an open shirt or jacket over a bare body",
              "underwear pulled to one side")
# Dealt in an adult set only when the request asks for clothing; otherwise everyone wears NOTHING (the owner's rule:
# live adult sets dealt these came out mostly dressed).
ADULT_CLOTHING = (*BARE_BELOW, "a top pushed up to the chest, underwear on", "a full outfit pushed open or aside")
# A clothing state or build said for men: live writers put a man in the stockings of "socks or stockings", and a
# 33-year-old man was dealt "petite".
FOR_MEN = {"nothing but socks or stockings": "nothing but socks", "petite": "wiry"}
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
               "off to one side", "beside them")
# Which one thing an adult image says of the genitals it shows (rules.KREA_ADULT): asked for one detail each time, the
# writer gave every image the same word, and asked for size, state and colour, the same three ("large, thick, tan").
# "" names them with no describing word: given their size or shape, the writer said "thick" in half the images, or a
# measurement ("6-inch").
GENITAL_DETAILS = ("their state", "", "")
# Each person's natural skin detail: the references name one (tan lines, freckles, fine body hair, small blemishes)
# where live sets gave only a skin colour.
SKIN_DETAILS = ("freckles across the nose and shoulders", "faint tan lines", "fine light hair on the arms",
                "a few small moles", "visible pores and a light flush on the cheeks", "a few small blemishes on the cheeks",
                "smooth skin with a soft natural sheen", "a light scatter of freckles", "a light dusting of body hair",
                "a small beauty spot on one cheek", "sun-warmed shoulders", "faint lines from a waistband")
# Hair colours a photographed adult has: the built-in looks also hold dyed and grey ones (Subjects packs), which the
# owner's photo sets showed on people in their twenties. One of these replaces a dealt look's colour the idea does
# not ask for (dataset.natural_hair).
HAIR_COLOURS = ("jet black", "dark brown", "chestnut brown", "light brown", "ash brown", "dark blonde",
                "honey blonde", "golden blonde", "auburn", "copper red", "strawberry blonde", "black")
EXPRESSIONS = ("a proud smile", "a shy look with flushed cheeks", "a playful grin", "a smug raised eyebrow",
               "a calm neutral gaze", "a soft inviting smile", "an open-mouthed laugh", "a sulky pout",
               "a focused look", "a teasing smirk", "parted lips and half-closed eyes", "a surprised look")
# Adult sets: faces that belong to someone in the middle of the act. Dealt from the list above, live sets gave people
# mid-act a calm neutral gaze, a surprised look or a sulky pout.
ADULT_EXPRESSIONS = ("parted lips and half-closed eyes", "a flushed, open-mouthed look", "a teasing smirk",
                     "a playful grin", "eyes closed and the head tipped back", "biting the lower lip",
                     "a heavy-lidded gaze at the camera", "a soft smile and flushed cheeks",
                     "brows drawn together and the mouth open", "a confident look straight at the camera",
                     "a shy smile with flushed cheeks", "a flushed, sweaty face with the mouth open")
# A face whose mouth is part of the act shows what it feels with the eyes and brows alone.
BUSY_MOUTH_EXPRESSIONS = ("eyes raised to the camera", "eyes half-closed", "eyes closed",
                          "a heavy-lidded gaze at the camera", "brows raised and eyes on the camera",
                          "eyes glancing up, brows drawn together", "flushed cheeks and half-closed eyes",
                          "wide eyes looking up")
