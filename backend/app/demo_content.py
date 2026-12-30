"""Fictional conversations used to seed DEMO DATA.

Every line here was written for this project. Nothing is taken from a real recording, person
or facility. Ask a native speaker to check the Kannada and Hindi lines before presenting.
"""

from dataclasses import dataclass, field

from app.models import Category as C
from app.models import Priority as P


@dataclass(frozen=True)
class Line:
    speaker: str
    text: str
    translation: str | None = None


@dataclass(frozen=True)
class Conversation:
    title: str
    language: str
    lines: tuple[Line, ...]
    summary: str
    # The remaining fields are only set when the conversation raises an alert.
    category: C | None = None
    priority: P | None = None
    evidence: tuple[int, ...] = ()
    reasoning: str = ""
    uncertainties: tuple[str, ...] = field(default=())


A, B = "Speaker 1", "Speaker 2"

CONCERNS: tuple[Conversation, ...] = (
    Conversation(
        "Yard dispute follow-up call", "en",
        (
            Line(A, "You told them it was me in the yard, didn't you?"),
            Line(B, "I only said what I saw. Leave it alone."),
            Line(A, "Say my name again and you will regret it. I mean that."),
            Line(B, "I don't want any trouble with you."),
        ),
        "One speaker confronts another about a report made after a yard dispute.",
        C.THREATENING_STATEMENT, P.HIGH, (2,),
        "The statement is conditional and aimed at the listener, follows an accusation, and is "
        "restated with emphasis. The listener responds as if it was meant seriously.",
        ("No specific act is named.", "The relationship between the speakers is unknown."),
    ),
    Conversation(
        "Corridor exchange, evening", "kn",
        (
            Line(A, "ನಿನ್ನೆ ನೀನು ಏನು ಹೇಳಿದೆ ಅಂತ ನನಗೆ ಗೊತ್ತಾಯಿತು.",
                 "I found out what you said yesterday."),
            Line(B, "ನಾನು ಏನೂ ಹೇಳಿಲ್ಲ, ಬಿಟ್ಟುಬಿಡು.", "I didn't say anything, leave it."),
            Line(A, "ಇನ್ನೊಮ್ಮೆ ನನ್ನ ಹೆಸರು ಹೇಳಿದರೆ ನಿನ್ನನ್ನು ಸುಮ್ಮನೆ ಬಿಡುವುದಿಲ್ಲ.",
                 "If you mention my name again, I won't let you off."),
            Line(B, "ಸರಿ, ಜಗಳ ಬೇಡ.", "Fine, let's not fight."),
        ),
        "A speaker warns another person not to mention their name again.",
        C.THREATENING_STATEMENT, P.HIGH, (2,),
        "A direct warning with a stated condition, following a complaint about something the "
        "listener said. The listener tries to calm the exchange.",
        ("The phrase can also be used in ordinary arguments.",),
    ),
    Conversation(
        "Dormitory argument", "hi",
        (
            Line(A, "तू बिल्कुल बेकार आदमी है, तुझसे कुछ नहीं होता।",
                 "You are completely useless, you can't do anything."),
            Line(B, "तमीज़ से बात कर।", "Speak with respect."),
            Line(A, "तेरी औक़ात ही क्या है, चुपचाप बैठ।", "Who do you think you are? Sit quietly."),
            Line(B, "बस कर, झगड़ा मत कर।", "Enough, don't start a fight."),
        ),
        "Two people argue. One uses repeated demeaning language.",
        C.ABUSIVE_LANGUAGE, P.LOW, (0, 2),
        "Repeated demeaning remarks are directed at the listener, who objects. There is no "
        "threat or instruction.",
        ("This may be a one-off argument.",),
    ),
    Conversation(
        "Work detail disagreement", "en",
        (
            Line(A, "You did the whole row wrong again."),
            Line(B, "Nobody showed me how."),
            Line(A, "Because you're too stupid to learn. Everyone here says so."),
            Line(B, "Stop calling me that every single day."),
        ),
        "A disagreement over work turns into repeated insults.",
        C.ABUSIVE_LANGUAGE, P.MEDIUM, (2, 3),
        "The insult is personal, and the reply suggests that it happens every day, which "
        "points to a pattern and not a single outburst.",
        ("The pattern is claimed by one speaker only.",),
    ),
    Conversation(
        "Canteen account conversation", "en",
        (
            Line(A, "Your family sent money this week. Half of it goes to my account."),
            Line(B, "That's for my medicines."),
            Line(A, "Then ask them for more. You know what happens to people who say no to us."),
            Line(B, "Okay. I'll ask them on Sunday."),
        ),
        "One speaker demands a share of money sent by the other person's family.",
        C.INTIMIDATION_COERCION, P.HIGH, (0, 2),
        "A demand for money is backed by an implied consequence, and the listener agrees after "
        "first objecting. The pressure is contextual: no single word is threatening.",
        ("The implied consequence is not described.",),
    ),
    Conversation(
        "Conversation before a hearing", "hi",
        (
            Line(A, "तुझे पता है न कल क्या कहना है?", "You know what you have to say tomorrow, right?"),
            Line(B, "मैं झूठ नहीं बोलना चाहता।", "I don't want to lie."),
            Line(A, "सोच ले, तेरे घर वाले बाहर अकेले हैं।",
                 "Think about it. Your family is alone out there."),
            Line(B, "मेरे घर वालों को इसमें मत ला।", "Don't bring my family into this."),
        ),
        "A speaker pressures another person about what to say the next day.",
        C.INTIMIDATION_COERCION, P.HIGH, (2,),
        "The mention of the listener's family comes straight after they refuse to lie, which "
        "gives an otherwise neutral sentence a coercive meaning.",
        ("It is unclear what statement is being discussed.",),
    ),
    Conversation(
        "Workshop side conversation", "en",
        (
            Line(A, "After evening count, by the workshop. The three of us."),
            Line(B, "And if he doesn't come alone?"),
            Line(A, "Then we wait. He's not walking out of there on his feet."),
            Line(B, "Fine. Tell the other two."),
        ),
        "Two speakers agree on a time, a place and people for a confrontation.",
        C.PLANNED_VIOLENCE, P.CRITICAL, (0, 2),
        "A time, a place and participants are agreed, together with a stated intention to "
        "injure someone. The second speaker accepts and passes it on.",
        ("The intended person is not named.", "The date is not stated."),
    ),
    Conversation(
        "Call booth conversation", "en",
        (
            Line(A, "How long is the drive when they take you for the hearing?"),
            Line(B, "An hour maybe. Why do you ask?"),
            Line(A, "Because that's the only time there's nobody around. Think about it."),
            Line(B, "Don't say these things on the phone."),
        ),
        "A speaker asks about an escorted journey and hints at an opportunity.",
        C.ESCAPE_DISCUSSION, P.HIGH, (2, 3),
        "Questions about an escorted journey are linked to a lack of supervision, and the "
        "listener asks to stop discussing it by phone.",
        ("Escape is implied, not stated.", "It could be idle talk."),
    ),
    Conversation(
        "Barrack conversation, night", "kn",
        (
            Line(A, "ನನಗೆ ಇಲ್ಲಿ ಇನ್ನು ಇರಲು ಆಗುವುದಿಲ್ಲ.", "I can't stay here any longer."),
            Line(B, "ಎಲ್ಲರಿಗೂ ಹಾಗೇ ಅನಿಸುತ್ತದೆ.", "Everyone feels that way."),
            Line(A, "ಆಸ್ಪತ್ರೆಗೆ ಕರೆದುಕೊಂಡು ಹೋಗುವ ದಿನ ಹೊರಗೆ ಹೋಗಲು ದಾರಿ ಸಿಗಬಹುದು.",
                 "The day they take me to hospital, there may be a way out."),
            Line(B, "ಅಂಥ ಮಾತು ಬೇಡ, ಶಿಕ್ಷೆ ಹೆಚ್ಚಾಗುತ್ತದೆ.",
                 "Don't talk like that, your sentence will get longer."),
        ),
        "A distressed speaker mentions leaving during a hospital visit.",
        C.ESCAPE_DISCUSSION, P.MEDIUM, (2,),
        "The speaker links a hospital visit to a way out, and the listener understands it as "
        "an escape reference.",
        ("There is no plan or preparation.", "It may express frustration or low mood."),
    ),
    Conversation(
        "Call about a hidden item", "en",
        (
            Line(A, "Is the thing still behind the panel?"),
            Line(B, "Yes, but the battery is dead."),
            Line(A, "I'll get you a charger through the laundry on Friday."),
            Line(B, "Make sure nobody checks the bag."),
        ),
        "Two speakers discuss a hidden device and how to get a charger for it.",
        C.PROHIBITED_ACTIVITY, P.MEDIUM, (0, 2, 3),
        "A concealed battery-powered item, a delivery route and avoiding a bag check are "
        "mentioned together, which suggests a prohibited device.",
        ("The item is never named.",),
    ),
    Conversation(
        "Conversation near the wash area", "kn",
        (
            Line(A, "ಆ ಫೋನ್ ಇನ್ನೂ ನಿನ್ನ ಹತ್ತಿರ ಇದೆಯಾ?", "Do you still have that phone?"),
            Line(B, "ಇಲ್ಲಿ ಅದರ ಬಗ್ಗೆ ಮಾತಾಡಬೇಡ.", "Don't talk about that here."),
            Line(A, "ರಾತ್ರಿ ಒಂದು ಕರೆ ಮಾಡಬೇಕು, ಆಮೇಲೆ ವಾಪಸ್ ಕೊಡುತ್ತೇನೆ.",
                 "I need to make one call tonight, then I'll give it back."),
            Line(B, "ನಾಳೆ ನೋಡೋಣ.", "We'll see tomorrow."),
        ),
        "A speaker asks to borrow a phone for a call at night.",
        C.PROHIBITED_ACTIVITY, P.MEDIUM, (0, 2),
        "The request to use a phone at night, and the reply not to discuss it, suggest an "
        "unauthorized device.",
        ("The phone could be an authorized facility phone.",),
    ),
    Conversation(
        "Infirmary desk call", "en",
        (
            Line(A, "Please, is someone there? He's fallen and he's not answering me."),
            Line(B, "Is he breathing?"),
            Line(A, "Barely. His lips are turning blue. Please hurry."),
            Line(B, "Stay with him. Help is on the way."),
        ),
        "A speaker asks for urgent medical help for someone who has collapsed.",
        C.EMERGENCY_DISTRESS, P.CRITICAL, (0, 2),
        "A direct request for help describes a collapse and signs of poor breathing. The tone "
        "is urgent throughout.",
        ("The exact location is not stated.",),
    ),
    Conversation(
        "Block B night call", "kn",
        (
            Line(A, "ಸರ್, ಇವನಿಗೆ ಉಸಿರಾಡಲು ಕಷ್ಟ ಆಗುತ್ತಿದೆ.",
                 "Sir, he is having difficulty breathing."),
            Line(B, "ಎಷ್ಟು ಹೊತ್ತಿನಿಂದ?", "Since when?"),
            Line(A, "ಅರ್ಧ ಗಂಟೆಯಿಂದ. ದಯವಿಟ್ಟು ಬೇಗ ಡಾಕ್ಟರನ್ನು ಕರೆಯಿರಿ.",
                 "For half an hour. Please call the doctor quickly."),
            Line(B, "ಅವನನ್ನು ಕೂರಿಸಿ, ನಾನು ಹೇಳುತ್ತೇನೆ.", "Sit him up, I will tell them."),
        ),
        "A speaker reports that someone is struggling to breathe and asks for a doctor.",
        C.EMERGENCY_DISTRESS, P.CRITICAL, (0, 2),
        "An explicit request for a doctor, with a symptom and how long it has lasted.",
        (),
    ),
    Conversation(
        "Morning welfare call", "hi",
        (
            Line(A, "साहब, मेरे सीने में बहुत दर्द हो रहा है।", "Sir, I have severe chest pain."),
            Line(B, "कब से हो रहा है?", "Since when?"),
            Line(A, "सुबह से, अब बाँह भी सुन्न हो रही है। डॉक्टर को बुला दीजिए।",
                 "Since morning, and now my arm is going numb. Please call a doctor."),
            Line(B, "लेट जाओ, मैं अभी बुलाता हूँ।", "Lie down, I'm calling one now."),
        ),
        "A speaker reports chest pain and arm numbness and asks for a doctor.",
        C.EMERGENCY_DISTRESS, P.HIGH, (0, 2),
        "The speaker describes worsening symptoms and asks directly for medical help.",
        ("It is unclear whether help has already arrived.",),
    ),
)

ROUTINE: tuple[Conversation, ...] = (
    Conversation(
        "Cricket final discussion", "en",
        (
            Line(A, "We're going to kill them in the final on Sunday."),
            Line(B, "With that bowling? They'll destroy you."),
            Line(A, "Their captain is dead scared of our spinners."),
            Line(B, "Fine, loser washes the plates for a week."),
        ),
        "Friendly talk about a cricket match. Violent words are used as sporting slang, and no "
        "concern was raised.",
    ),
    Conversation(
        "Talking about a film", "en",
        (
            Line(A, "Then he says he'll burn the whole place down, and the lights go out."),
            Line(B, "Is that before or after the interval?"),
            Line(A, "After. The villain was the brother all along."),
            Line(B, "Don't tell me the ending."),
        ),
        "One speaker retells a film. The threat is quoted from the story, and no concern was "
        "raised.",
    ),
    Conversation(
        "Weekly family call", "kn",
        (
            Line(A, "ಅಮ್ಮ, ಊಟ ಆಯ್ತಾ?", "Mother, have you eaten?"),
            Line(B, "ಆಯ್ತು ಮಗ. ನಿನ್ನ ಆರೋಗ್ಯ ಹೇಗಿದೆ?", "Yes, child. How is your health?"),
            Line(A, "ಚೆನ್ನಾಗಿದ್ದೇನೆ. ಮುಂದಿನ ವಾರ ಭೇಟಿಗೆ ಬನ್ನಿ.", "I'm fine. Come and visit next week."),
            Line(B, "ಖಂಡಿತ ಬರುತ್ತೇವೆ.", "We will certainly come."),
        ),
        "A family call about health and an upcoming visit.",
    ),
    Conversation(
        "Call about a hearing date", "hi",
        (
            Line(A, "वकील साहब ने कहा अगली तारीख़ पंद्रह को है।",
                 "The lawyer said the next date is the fifteenth."),
            Line(B, "काग़ज़ तैयार हैं?", "Are the papers ready?"),
            Line(A, "हाँ, भाई सब लेकर आएगा।", "Yes, my brother will bring everything."),
            Line(B, "अच्छा है, चिंता मत कर।", "Good, don't worry."),
        ),
        "A call about a hearing date and paperwork.",
    ),
    Conversation(
        "Vocational class discussion", "en",
        (
            Line(A, "The carpentry exam is on Thursday."),
            Line(B, "I still can't get the joints to sit flat."),
            Line(A, "Come early tomorrow, I'll show you."),
            Line(B, "Thanks. I really want that certificate."),
        ),
        "Two speakers prepare for a carpentry exam.",
    ),
)
