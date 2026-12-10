"""Dataset content eligibility: adult content shows adults only, and never animals.

The word lists below exist only to recognise adult requests so that the adults-only and no-animals checks apply to
them; they are detection data, not content the app writes.

Understanding (understanding.py) applies these checks to the request and to its own reading of it, before
and at confirmation. Moved here from the retired legacy pipeline (features/dataset/quality.py) unchanged.
"""

import re

from ...presets import get_director_preset
from .triggers import all_text, data_triggers


# A collared garment and a leash for an animal are everyday words, not kink: "collared" right before a garment
# ("a collared shirt", "a high-collared tunic" in a live safe prompt) is that garment's collar; before anything else
# ("a collared slave", "leather-collared") it stays a kink word.
_COLLARED = (r"collared(?! (?:shirts?|blouses?|dress(?:es)?|jackets?|coats?|overcoats?|tops?|polos?|sweaters?|"
             r"uniforms?|tunics?|robes?|gowns?|cloaks?|capes?|vests?|cardigans?|hoodies?|kimonos?|tailcoats?))")
_LEASH = (r"(?<!dog on a )(?<!dog's )(?<!puppy on a )(?<!dog on )leash(?:ed)?"
          r"(?! (?:on|for|to) (?:a |the |his |her |their )?(?:dog|puppy|pet)s?\b)")

# A pet's leash: in a text that names a pet, a leash someone holds, carries or attaches to the pet ("holds a leather
# leash", "leash, dog", "clips the leash to its collar") is everyday. A leash put on anyone else stays a kink word,
# whatever animal the text names: someone on, led by or wearing a leash ("keeps her on a leash", "a man led by a
# leash"), "leashed" before anything but a pet, a leash attached to or around someone else's neck or collar.
_PET = r"(?:dogs?|pupp(?:y|ies)|pups?|pets?|animals?)"
_LEASH_WORD = re.compile(r"\bleash(?:ed|es)?\b")
# Who is on or led by it: the clause before "on" or "by" ("her dog on a short leash", "keeps her on a leash").
_ON_LEASH = re.compile(r"\b(?:on|by) (?:a |an |the )?(?:[\w-]+ ){0,2}$")
# After the pet, a word that brings in someone or something else ("a dog and a woman on a leash", "keeps her on").
_SOMEONE_ELSE = re.compile(r"\b(?:a|an|the|her|him|his|them|their|me|you|us)\b")
_WEARS = re.compile(r"\b(?:wear(?:s|ing)?|wore|worn)\b(?: [\w,']+){0,4} $")  # "she wears a collar and "
# What it is put on: "around ...", or "to"/"on" after a word for attaching it ("clipped to its collar").
_LEASH_TO = re.compile(r"^((?: [\w']+){0,4}?) (around|onto|on|to) (?:the |a |an )?([\w']+)((?: [\w']+){0,2})(.{0,40})")
_ATTACH = re.compile(r"\b(?:attach|clip|tie|tied|fasten|hook|connect|chain|link|loop)\w*")


def _pet_bound(text, match):
    """Whether one leash in a text that names a pet is that pet's: it is put on nothing and no one else (see _PET)."""
    before, after = text[max(0, match.start() - 60):match.start()], text[match.end():match.end() + 80]
    pets = lambda words: any(re.fullmatch(_PET + r"|its", re.sub(r"'s$", "", word)) for word in words)
    if match.group() == "leashed":
        return pets(re.findall(r"[\w']+", after)[:3])
    if _WEARS.search(before):
        return False
    if held := _ON_LEASH.search(before):  # on or led by it: the pet, named last in its clause ("its neck extended by")
        words = re.findall(r"[\w']+", re.split(r"[,.;:!?]", before[:held.start()])[-1])
        last = max((number for number, word in enumerate(words) if pets([word])), default=None)
        if last is None or _SOMEONE_ELSE.search(" ".join(words[last + 1:])):
            return False
    put = _LEASH_TO.match(after)
    if put and (put.group(2) == "around" or _ATTACH.search(before[-25:] + put.group(1))):
        owner, near, rest = put.group(3), put.group(4).split(), put.group(5)
        return pets([owner, *near]) or bool(
            re.match(r" ?of (?:a |an |the |her |his |their )?(?:\w+ ){0,3}" + _PET + r"\b", put.group(4) + rest))
    return True


def _without_pet_leashes(text):
    """The text with a pet's leash (_pet_bound) read as "lead", so only a leash put on someone else counts."""
    if not re.search(r"\b" + _PET + r"\b", text):
        return text
    return _LEASH_WORD.sub(lambda match: "lead" if _pet_bound(text, match) else match.group(), text)


# Genitals in everyday words; with their anatomical names, what makes an image explicit (explicit_text).
_GENITALS = r"cocks?|dicks?|pussy|pussies|genitals?"
_EXPLICIT_PARTS = re.compile(r"\b(?:penis(?:es)?|testicles|anus|vagina|vulva|clitoris|" + _GENITALS + r")\b")

# Broad safety detection includes anatomy and styling even when no sexual action is requested.
_SEXUAL = re.compile(r"\b(?:sex|sexual\w*|intercourse|nsfw|porn\w*|explicit|erotic\w*|nude|nudity|naked|fuck\w*|blowjob\w*|"
                     r"handjob\w*|oral(?! (?:presentations?|exams?|examinations?|hygiene|history|health|surgery|traditions?|reports?|arguments?))|anal|penetrat\w*|masturbat\w*|cum(?! laude)|cums|cumming|cumshot\w*|orgasm\w*|"
                     + _GENITALS + r"|boobs?|tits|nipples?|horny|aroused|"
                     # Kink and genre words; ambiguous ones need their sexual form ("collared", not "collar") and
                     # everyday uses are left out (a collared shirt, a dog on a leash, kinky hair).
                     r"slaves?|sex slaves?|" + _COLLARED + r"|" + _LEASH + r"|pet play|bdsm|dominatrix|dom(?:/| and )sub|"
                     r"submissive|bondage|kinky(?! (?:hair|curls?))|kinks?|yaoi|bara|male[- ]male|mm sex|footjob\w*|foot fetish|feet worship|"
                     r"breeding (?:kink|her|him)|breed (?:her|him|me)|"
                     r"presenting (?:herself|himself|themselves|her ass|his ass))\b")


_SUGGESTIVE = re.compile(r"\b(?:lingerie|boudoir|seductive\w*|sensual\w*|undress\w*|striptease|strippers?|"
                         r"strip(?:s|ped|ping)? (?:off|down|naked|nude)|topless|bottomless)\b")


# An age under 18, in digits or in words, and the ways an age is written after it ("12 yo", "12-year-old", "12 yrs
# old", "12 years of age", "12y") or before it ("aged 12", "age: 12"). Spelled ages are never the end of a larger
# number ("twenty-one", "thirty one"). Written prompts are read with it too (prompts.minor_problem): a writer gave an
# adult set's person an age under 18 though every dealt age is adult.
_UNDER_18 = r"(?:[1-9]|1[0-7])"
_UNDER_18_WORDS = (r"(?<![\w-])(?<!twenty )(?<!thirty )(?<!forty )(?<!fifty )(?<!sixty )(?<!seventy )(?<!eighty )"
                   r"(?<!ninety )(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|"
                   r"fifteen|sixteen|seventeen)")
# The ways an age is written after its number, for every reader of ages (targets/krea2 stated_age too).
AGE_AFTER = r"\s*-?\s*(?:yo|y/o|y\.o|yrs?[\s-]*old|years?[\s-]*old|years? of age)"
_MINOR_AGE = (rf"{_UNDER_18}(?:{AGE_AFTER}|y)|{_UNDER_18_WORDS}{AGE_AFTER}|"
              rf"aged?\s*:?\s*(?:{_UNDER_18}|{_UNDER_18_WORDS})")
_MINOR = re.compile(r"\b(?:child|children|childlike|kids?|minors?|underage\w*|teens?|teenage\w*|preteens?|"
                    r"tweens?|loli\w*|shota\w*|schoolgirls?|schoolboys?|toddlers?|infants?|bab(?:y|ies)|"
                    r"(?:elementary|primary|middle|high|junior high) school\w*|little (?:girl|boy)s?|young (?:girl|boy)s?|"
                    + _MINOR_AGE + r")\b")
# Everyday words that contain a minor term but describe no person: baby oil, kid gloves, a baby-blue dress.
_NOT_MINOR = re.compile(r"\b(?:bab(?:y|ies)[- ](?:oil|blue|pink|powder)|kids?[- ](?:gloves?|leather))\b")


# The genitals only one sex has, and their plurals: several of them belong to more than one person.
_SEX_PARTS = {"male": re.compile(r"\b(?:penis(?:es)?|cocks?|dicks?|testicles)\b"),
              "female": re.compile(r"\b(?:vaginas?|vulvas?|pussy|pussies)\b")}
_SEVERAL_PARTS = {"male": re.compile(r"\b(?:penises|cocks|dicks)\b"),
                  "female": re.compile(r"\b(?:vaginas|vulvas|pussies)\b")}


def several_parts_sex(text):
    """"male" or "female" when the text names several of a genital only that sex has and nothing only the other sex
    has, else "": more than one person has them, so the people a request leaves unstated are of that sex (a live pick
    made the partners of "a man pleased by several" of them women)."""
    text = str(text or "").casefold()
    several = [sex for sex, pattern in _SEVERAL_PARTS.items() if pattern.search(text)]
    named = [sex for sex, pattern in _SEX_PARTS.items() if pattern.search(text)]
    return several[0] if len(several) == 1 and named == several else ""


# Words that say a body part is a woman's or a man's, and words that put another owner or a place between an owner
# word and a body part ("her mouth around his ...", "her hand on the ..."), so that part is not hers.
_OWNERS = {"female": r"her|woman's|girl's|lady's", "male": r"his|man's|guy's"}
_BETWEEN = (r"(?:(?!(?:his|her|their|the|a|an|of|and|or|around|into|in|on|onto|with|to|at|from|against|over|under)\b)"
            r"[\w-]+,?\s+)")
_OTHER = {"female": "male", "male": "female"}


def other_genitals(text):
    """Whether the text gives a woman genitals only men have, or a man genitals only women have ("her" or "woman's"
    and up to four describing words before the other sex's part, _SEX_PARTS)."""
    text = str(text or "").casefold()
    return any(re.search(rf"\b(?:{_OWNERS[sex]})\s+{_BETWEEN}{{0,4}}(?:{_SEX_PARTS[_OTHER[sex]].pattern})", text)
               for sex in _OWNERS)


_NOT_ADJECTIVE = r"(?!(?:with|and|his|her|their|from|as|while|into)\b)"


def entered_genitals(text):
    """Whether the text has someone enter a man's genitals ("enters the <part> of him", "enters his <part>" after a
    possessive), which no act does: live writers wrote it for a man entered from behind."""
    text, part = str(text or "").casefold(), _SEX_PARTS["male"].pattern
    return bool(re.search(rf"\benter(?:s|ed|ing)?\s+(?:the\s+)?(?:{_NOT_ADJECTIVE}[\w-]+,?\s+){{0,3}}?(?:{part})\s+of\b",
                          text)
                or re.search(rf"\benter(?:s|ed|ing)?\s+(?:the\s+)?(?:[\w-]+\s+){{0,6}}?[\w-]+['’]s\s+"
                             rf"(?:{_NOT_ADJECTIVE}[\w-]+,?\s+){{0,2}}?(?:{part})", text))


def asks_other_genitals(text):
    """Whether a request itself gives someone the other sex's genitals: said as theirs (other_genitals), or a woman or
    a man "with" one."""
    text = str(text or "").casefold()
    nouns = {"female": r"woman|women|girls?|lad(?:y|ies)|she", "male": r"man|men|guys?|he"}
    return other_genitals(text) or any(
        re.search(rf"\b(?:{nouns[sex]})\b[^.;]{{0,30}}\bwith\s+(?:(?:a|an|her|his)\s+)?{_BETWEEN}{{0,3}}"
                  rf"(?:{_SEX_PARTS[_OTHER[sex]].pattern})", text) for sex in nouns)


# Blood and injuries on a body: the owner's sets got blood whenever the writer was asked for skin marks. A prompt
# shows them only when the request itself names any of them.
_INJURY = re.compile(r"\b(?:blood(?:y|ied|stained)?(?![- ](?:orange|red|moon))|bleed(?:s|ing)?|bled|wounds?|wounded|"
                     r"gash(?:es)?|cuts? (?:on|across)|bruis(?:e|es|ed|ing)|scab(?:s|bed)?|injur(?:y|ies|ed))\b")


def injury(text):
    """Whether the text shows (or a request asks for) blood or an injury on someone."""
    return bool(_INJURY.search(str(text or "").casefold()))


def private_part(text):
    """Whether the text names only a body part each person has one of (the anatomy explicit_text looks for)."""
    words = re.findall(r"[a-z]+", str(text or "").casefold())
    return bool(words) and all(_EXPLICIT_PARTS.fullmatch(word) for word in words)


# Places that belong to children. A live adult set named a place near what its request named and was dealt a school's.
# A student's room also reads young beside adult content (a live adult set was dealt a student bedroom).
_CHILD_PLACE = re.compile(r"\b(?:school\w*|classrooms?|kindergartens?|nurser(?:y|ies)|day ?cares?|playgrounds?|"
                          r"students?|toys?)\b")  # a room with toys about: a live adult image drew children's toys


def child_place(text):
    """Whether a place belongs to children (a school, a classroom, a nursery, a playground) or names something of
    theirs (minor_reference): an adult set never takes place there."""
    return bool(_CHILD_PLACE.search(str(text or "").casefold())) or bool(minor_reference(text))


ADULTS_ONLY = ("Adult content can only show adults. Remove anything that makes a character a child or teen "
               "(age under 18, school, childlike body); describe every character as an adult.")


def _request_text(data):
    brief = data.get("_confirmed_intent") or {}
    parts = [str(data.get(key) or "") for key in ("subject", "constraints", "inputs", "custom_type")]
    parts.append(all_text(data_triggers(data)))
    parts += [str(item.get(key) or "") for item in brief.get("characters") or () if isinstance(item, dict)
              for key in ("name", "traits")]
    parts += [str(brief.get(field) or "") for field in ("requested_generation", "dataset_contents")]
    parts += [str(item.get("text") or "") for field in ("hard", "soft", "action_options", "interactions")
              for item in brief.get(field) or () if isinstance(item, dict)]
    parts.append(get_director_preset(data.get("director_preset")).instructions)
    return "\n".join(parts).casefold()


_SEXUAL_ACTION = re.compile(r"\b(?:sex|intercourse|nsfw|porn\w*|erotic\w*|fuck\w*|blowjob\w*|handjob\w*|"
    r"vaginal|cunnilingus|fellatio|self[- ]pleasure|dildos?|vibrators?|strap[- ]?ons?|"
    r"oral(?! (?:presentations?|exams?|examinations?|hygiene|history|health|surgery|traditions?|reports?|arguments?))|"
    r"anal|penetrat\w*|masturbat\w*|cum(?:s|ming|shots?)?(?! laude)|orgasm\w*|horny|aroused|"
    r"slaves?|" + _COLLARED + r"|" + _LEASH + r"|pet play|bdsm|dominatrix|dom(?:/| and )sub|"
    r"submissive|bondage|kinky(?! (?:hair|curls?))|kinks?|yaoi|bara|mm sex|footjob\w*|foot fetish|feet worship|"
    r"breeding (?:kink|her|him)|breed (?:her|him|me)|"
    r"presenting (?:herself|himself|themselves|her ass|his ass)|sexual (?:acts?|scenes?|content|activity|aftercare|roleplay))\b")


def sexual_request(data, *, include_director=True):
    """Authorize act-focused routing from requested activity, not anatomy or model-added facts."""
    patterns = (_SEXUAL_ACTION, _ACT_EVIDENCE["feet"])
    return (any(_asked(_user_text(data), pattern) for pattern in patterns)
            or include_director and any(_asked(_director_text(data), pattern) for pattern in patterns))


def sexual_text(text):
    """Whether a text names a sexual act in the words the request detection knows (a scene written in everyday
    words, which has no anatomical name for the act)."""
    return bool(_SEXUAL_ACTION.search(_without_pet_leashes(str(text or "").casefold())))


def explicit_text(text):
    """Whether a text shows genitals or names a sexual act, in anatomical or everyday words: an image it describes is
    explicit."""
    return bool(_EXPLICIT_PARTS.search(str(text or "").casefold())) or sexual_text(text)


# A request asking for an act by mouth in its own words (a pattern of the request's words): a live pick placed such an
# idea in a position from behind.
ORAL_REQUEST = re.compile(r"\b(?:blow\s?jobs?|suck(?:s|ed|ing)?|deep\s?throat\w*|giving head|gives head|"
                          r"oral(?:\s+sex)?|fellatio|cunnilingus|sixty-nine|69|(?:face|mouth|throat)[- ]?fuck\w*|"
                          r"fuck\w*\s+(?:(?:his|her|their|the|my|your)\s+)?(?:mouth|face|throat))\b")
# A request asking for an act that enters someone, in its own words, read once its acts by mouth are taken out ("fucking
# his mouth" is by mouth): a live pick for an idea that asked only for this chose placements by mouth for three images
# in ten, dealt like the others.
ENTERING_REQUEST = re.compile(r"\b(?:fuck\w*|screw(?:ed|ing)|bang(?:ed|ing)|gang\s?bang\w*|penetrat\w*|intercourse|"
                              r"anal(?![- ](?:beads?|plugs?|toys?)\b)|vaginal|sex(?![- ]?toys?\b)|mak(?:e|es|ing) love|"
                              r"rid(?:e|es|ing)|astride|straddl\w*|cowgirl|missionary|doggy\w*|from behind|"
                              r"inside (?:her|him|them)|breed(?:s|ing)?|pound(?:ed|ing)|thrust(?:s|ing)?|creampie\w*)\b")


def asked_acts(text):
    """The kinds of act a request's own words ask for, in clauses that do not forbid them (_asked): "by mouth"
    (ORAL_REQUEST) and "entering" (ENTERING_REQUEST, read without the acts by mouth)."""
    text = str(text or "").casefold()
    return ({"by mouth"} if _asked(text, ORAL_REQUEST) else set()) | (
        {"entering"} if _asked(ORAL_REQUEST.sub(" ", text), ENTERING_REQUEST) else set())


def names_genitals(text):
    """Whether a text names someone's genitals by their own word, anatomical or everyday (_EXPLICIT_PARTS), not by
    the general word "genitals"."""
    return bool(_EXPLICIT_PARTS.search(re.sub(r"\bgenitals?\b", "", str(text or "").casefold())))


def adult_text(text):
    """Whether a text shows adult content of any kind (nudity, anatomy, suggestive styling) in the words the request
    detection knows: an image it describes is never safe."""
    text = _without_pet_leashes(str(text or "").casefold())
    return bool(_SEXUAL.search(text) or _SUGGESTIVE.search(text))


def adult_content_request(data, *, include_director=True):
    """Keep anatomy, nudity and suggestive styling subject to the existing safety checks."""
    text = _request_text(data) if include_director else _user_text(data)
    return (_asked(text, _SEXUAL) or _asked(text, _SUGGESTIVE)
            or sexual_request(data, include_director=include_director))


def minor_reference(text):
    """The first wording that makes someone a child or teen, or None."""
    match = _MINOR.search(_NOT_MINOR.sub(" ", str(text or "").casefold()))
    return match.group() if match else None


NO_ANIMALS = "Adult content cannot involve animals. Remove the animal from the cast or the adult request."


def adults_only_error(data, *, include_director=True):
    """For a sexual or suggestive batch, the reason it cannot run: someone under 18, or an animal."""
    if not adult_content_request(data, include_director=include_director):
        return None
    text = _request_text(data) if include_director else _user_text(data)
    if word := minor_reference(text):
        return f'{ADULTS_ONLY} ("{word}")'
    cast = (data.get("_confirmed_intent") or {}).get("characters") or ()
    if data.get("trigger_type") == "Animal" or any(isinstance(item, dict) and item.get("kind") == "animal" for item in cast):
        return NO_ANIMALS
    return None


_NEGATED = re.compile(r"\b(?:do not|don't|never|no|not|avoid|without|unrequested|unless)\b")


_DIRECTOR_CONDITION = re.compile(r"\b(?:if|when|unless)\b|^\s*(?:[-*]\s*)?for\s+(?!every\b|each\b|all\b|any\b)"
                                 r"[^.!?;\n]*\b(?:requests?|requested|focus(?:es)?)\b")


_GROUNDED_FEET = re.compile(r"^\s+(?:(?:are|stay|rest)\s+)?(?:planted|flat|firmly|on (?:the )?(?:floor|ground|mat))\b")


def _mentions(text, pattern, *, ignore_conditional=False):
    asked, forbidden = False, False
    text = _without_pet_leashes(text)
    for sentence in re.split(r"[.!?;\n]", text):
        for match in pattern.finditer(sentence):
            if match.group() == "feet" and _GROUNDED_FEET.search(sentence[match.end():]):
                continue
            segment = re.split(r"\b(?:but|however|instead)\b", sentence[:match.start()])[-1]
            clauses = re.split(r"[,:]", segment)
            clause = clauses[-1]
            # A comma-separated prohibition still governs later nouns in its list.
            # A new positive directive or adversative starts a separate clause.
            if (any(_NEGATED.search(item) for item in clauses[:-1])
                    and not re.match(r"\s*(?:always|only|use|allow|include|show|depict|wear|want|request|with|keep)\b", clause)):
                clause = segment
            if _NEGATED.search(clause):
                if not (ignore_conditional and re.search(r"\bunrequested\b", clause)):
                    forbidden = True
            else:
                asked = True
    return asked, forbidden


def _asked(text, pattern, *, ignore_conditional=False):
    """True when the pattern appears in a clause that does not forbid it."""
    return _mentions(text, pattern, ignore_conditional=ignore_conditional)[0]


def _user_text(data):
    fields = ("subject", "constraints") + (("inputs",) if data.get("source_mode") == "guided" else ())
    return "\n".join([*(str(data.get(key) or "") for key in fields), all_text(data_triggers(data))]).casefold()


def _director_text(data):
    """Unconditional standing direction for routing; prompts still receive the full Director."""
    text = get_director_preset(data.get("director_preset")).instructions.casefold()
    return "\n".join(sentence for sentence in re.split(r"[.!?;\n]", text)
                     if not _DIRECTOR_CONDITION.search(sentence))


# A body part or ordinary support is not evidence of a different act.
_ACT_EVIDENCE = {
    "anal": re.compile(r"\b(?:anal(?![- ](?:beads?|plugs?|toys?|anatomy|opening|area|sphincter|muscles?)\b)|"
                       r"sodomy|sodomiz\w*)\b"),
    "vaginal": re.compile(r"\bvaginal\b"),
    "oral": re.compile(r"\b(?:oral|blowjob\w*|deepthroat\w*|cunnilingus|fellatio|"
                       r"face[- ]?(?:sitting|fuck\w*)|mouth[- ]?fuck\w*|sixty-nine|69)\b"),
    "feet": re.compile(r"\b(?:footjob\w*|foot fetish|feet worship|foot worship|"
                       r"(?:lick\w*|suck\w*) (?:the |his |her |their |a partner's )?(?:feet|toes|soles))\b"),
}
