"""Made-up meetings with the answers a good summary gives, for scoring prompts.

Each expected item is a list of groups of words: it is found when every group has
at least one of its words in the line. "Traps" are things that must not appear:
rejected ideas, values that were later changed, and passing suggestions.

"dev" meetings are for trying changes. "test" meetings are only for checking the
chosen one, so that the prompt isn't fitted to its own exam. "new" ones were
written to check asking for the to-dos a second time, and have now been seen.
"""

from dataclasses import dataclass


@dataclass
class Todo:
    words: list[list[str]]
    # Who should own it: a speaker label, or "" when nobody took it.
    owner: str


@dataclass
class Meeting:
    id: str
    group: str
    lines: list[str]
    todos: list[Todo]
    decisions: list[list[list[str]]]
    decision_traps: list[list[list[str]]]
    todo_traps: list[list[list[str]]]


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


LAUNCH = Meeting(
    id="launch",
    group="dev",
    lines=_lines("""
    1: Okay, let's get going. The main thing today is the mobile app launch.
    2: Before that, did everyone see the crash numbers? We're at about two percent of sessions.
    3: I saw. Most of it is the photo upload on older phones.
    1: Is that going to be fixed before we launch?
    3: Yeah, I'll fix the upload crash this week.
    1: Good. The original launch date was the third of March.
    2: Marketing can't do the third. The press kit won't be ready.
    1: What if we move to the tenth?
    2: The tenth works for us.
    3: Works for engineering too.
    1: Then we launch on the tenth of March.
    2: Someone suggested a free month for early sign-ups. I'm not sure.
    3: That would cost a lot and we can't measure it.
    1: Agreed, let's not do the free month.
    2: Fine. We'll do the referral credit instead, five pounds each.
    1: Yes, referral credit it is.
    1: Can you draft the announcement email, Speaker 2?
    2: Sure, I can have a draft by Friday.
    3: The store listing screenshots are still from the old design.
    1: Right, those need to be redone before we submit. Nobody's picked that up.
    2: We should leave that for now and sort it out later, but it does have to happen.
    1: Also the support team needs a short help page for the referral credit.
    1: I'll write the help page, probably next Tuesday.
    3: One more thing. The payment provider's contract renews at the end of the month.
    2: Do we want to renegotiate?
    1: I don't know yet. Let's come back to that.
    3: I can pull the last six months of fees so we have numbers when we do.
    1: Please do.
    2: Analytics events for the referral flow aren't in yet either.
    3: I'll add the analytics events after the crash fix.
    1: Great. And could you book the launch review for the week after, Speaker 2?
    2: Will do.
    """),
    todos=[
        Todo([["fix"], ["upload", "crash"]], "Speaker 3"),
        Todo([["announcement", "email"]], "Speaker 2"),
        Todo([["screenshot"]], ""),
        Todo([["help page"]], "Speaker 1"),
        Todo([["fee"]], "Speaker 3"),
        Todo([["analytics"]], "Speaker 3"),
        Todo([["review"]], "Speaker 2"),
    ],
    decisions=[
        [["10", "tenth"], ["march", "launch"]],
        [["referral"]],
    ],
    decision_traps=[
        [
            [
                f"launch {word} {date}"
                for word in ("on", "on the", "date is", "date is the", "is on")
                for date in ("third of march", "3rd of march", "march 3", "3 march")
            ]
            + ["launch date is march third", "launch on march third"]
        ],
    ],
    todo_traps=[[["free month"]], [["renegotiat"]]],
)

OFFSITE = Meeting(
    id="offsite",
    group="dev",
    lines=_lines("""
    1: Quick one on the team offsite in June.
    2: I had a look at two venues. The farm one is cheaper, the lake one is closer.
    3: How much cheaper?
    2: About eight hundred. Farm is three thousand two hundred, lake is four thousand.
    1: Travel matters. Half the team doesn't drive.
    3: Then the lake.
    1: Yes, let's book the lake venue.
    2: I'll send them the deposit today.
    1: Thanks. Budget cap is five thousand all in, including food.
    3: Catering will need dietary requirements.
    1: Can you collect those, Speaker 3?
    3: Yep.
    2: Should we do the Thursday and Friday, or Friday and Saturday?
    1: Not Saturday. People have lives. Thursday and Friday.
    3: Fine by me.
    2: Someone has to sort transport from the station, by the way.
    1: Hmm. Let's figure out who nearer the time.
    3: And an agenda. Without one it turns into drinks.
    1: I'll put a rough agenda together by the end of April.
    2: Could we invite the contractors?
    1: Maybe. I'd need to check with finance whether that's allowed. I'll ask them.
    3: Last year the projector didn't work.
    2: Ha, yes. I'll ask the venue about AV when I send the deposit.
    1: Good. I think that's it.
    """),
    todos=[
        Todo([["deposit"]], "Speaker 2"),
        Todo([["dietary"]], "Speaker 3"),
        Todo([["transport"]], ""),
        Todo([["agenda"]], "Speaker 1"),
        Todo([["finance", "contractor"]], "Speaker 1"),
        Todo([["av", "projector", "audio"]], "Speaker 2"),
    ],
    decisions=[[["lake"]], [["thursday"]]],
    decision_traps=[
        [
            [
                "book the farm",
                "farm venue will be booked",
                "farm will be booked",
                "chose the farm",
                "go with the farm",
            ]
        ],
        [
            ["invite"],
            ["contractors will", "to invite contractors", "contractors are invited"],
        ],
    ],
    todo_traps=[],
)

INCIDENT = Meeting(
    id="incident",
    group="dev",
    lines=_lines("""
    1: So, the outage on Tuesday. Forty minutes of failed checkouts.
    2: Root cause was the certificate on the internal gateway. It expired.
    3: We had no alert for it.
    1: Why not?
    3: The monitoring only covers the public certificates. I can extend it to internal ones, that's maybe half a day.
    1: Do it. By when?
    3: Monday.
    2: I've already renewed the certificate, so nothing to do there.
    1: Customers who failed to pay, do we know who they are?
    2: We can get it from the gateway logs.
    1: Then please pull the list of affected customers.
    2: Okay.
    1: I'll write to them once I have it.
    3: We also said last time we'd have a runbook for gateway failures.
    2: We did say that. It never got written.
    1: It needs writing. I don't want to assign it in this meeting.
    2: Should we move the gateway to the managed service?
    3: It'd avoid this class of problem, but it's a big migration.
    1: Not now. We're not migrating this quarter.
    2: Then at least automate certificate renewal. I'd like to do that.
    1: Agreed, automate it. That's yours.
    3: The status page also took twenty minutes to update.
    1: From now on the on-call person updates the status page within five minutes. Everyone okay with that?
    2: Yes.
    3: Yes.
    1: I'll add that to the on-call guide.
    2: Finance asked for the revenue we lost. Rough figure is fine.
    3: I can estimate it from last week's Tuesday.
    1: Great, send it to me when you have it.
    """),
    todos=[
        Todo([["monitor", "alert"]], "Speaker 3"),
        Todo([["list", "affected"], ["customer"]], "Speaker 2"),
        Todo(
            [["write", "contact", "email", "notify", "reach"], ["customer"]],
            "Speaker 1",
        ),
        Todo([["runbook"]], ""),
        Todo([["automat"], ["renew", "certificate"]], "Speaker 2"),
        Todo([["on-call", "on call"], ["guide"]], "Speaker 1"),
        Todo([["revenue", "lost", "loss"]], "Speaker 3"),
    ],
    decisions=[[["migrat"]], [["status page"], ["five", "5"]]],
    decision_traps=[
        [
            ["move", "migrate"],
            ["gateway will move", "decided to migrate", "to move the gateway"],
        ],
    ],
    todo_traps=[[["renew the certificate", "renew certificate", "renew the expired"]]],
)

HIRING = Meeting(
    id="hiring",
    group="test",
    lines=_lines("""
    1: We have the budget for one more designer. Let's sort the process.
    2: Last time we did four rounds and lost two candidates.
    1: What would you cut?
    2: The take-home task. People hate it.
    3: I'd keep something practical. A one hour live exercise instead?
    2: That works.
    1: Okay, no take-home, one hour live exercise. Three rounds total.
    3: I can design the exercise.
    1: Lovely. Draft by the twelfth?
    3: Sure.
    2: The job advert is two years old.
    1: Could you rewrite it?
    2: I can, this week.
    1: Salary band. I was going to say sixty.
    3: The market's moved. Sixty five at least.
    1: All right, top of the band is sixty five. I need to get that signed off by HR, I'll email them.
    2: Where do we post it?
    3: The usual two job boards. I wouldn't bother with the agency, they're expensive.
    1: Agreed, no agency.
    2: We also need interviewers who aren't just the three of us.
    1: True. Somebody should ask the product team for a volunteer.
    2: Yeah, someone should.
    3: And the portfolio review scorecard needs updating for the new rounds.
    2: I'll take the scorecard.
    1: One thing, I'm away the week of the twentieth.
    3: We'll avoid that week for interviews then.
    """),
    todos=[
        Todo([["exercise"]], "Speaker 3"),
        Todo(
            [
                ["advert", "job ad", "job description", "posting"],
                ["rewrite", "update", "redraft", "write"],
            ],
            "Speaker 2",
        ),
        Todo([["hr"]], "Speaker 1"),
        Todo([["volunteer", "product team"]], ""),
        Todo([["scorecard"]], "Speaker 2"),
    ],
    decisions=[
        [["take-home", "live exercise", "three rounds", "3 rounds"]],
        [["65", "sixty five", "sixty-five"]],
        [["agency"]],
    ],
    decision_traps=[[["four rounds", "4 rounds"], ["will be", "process is"]]],
    todo_traps=[[["agency"], ["contact", "use", "engage"]]],
)

_ROADMAP_TALK = """
    1: Let's walk through the quarter. Search first.
    2: Search usage is up since the redesign, about thirty percent more queries.
    3: But zero result searches are up too.
    2: Yes, mostly typos. We don't handle them at all.
    1: Is typo tolerance a big job?
    3: Two weeks or so if we use what the search engine already offers.
    1: Let's do it this quarter.
    3: I'll write the technical plan for typo tolerance by next Wednesday.
    1: Good. Next, exports.
    2: Big customers keep asking for scheduled exports.
    3: How many is big?
    2: Five, but they're a third of revenue.
    1: We're not building scheduled exports until the billing work is done. That's final for this quarter.
    2: Then I need to tell those five something.
    1: Yes, you tell them. Be honest about the timing.
    2: Will do.
    1: Billing. Where are we?
    3: The new invoice format is half done. The tax fields are the hard part.
    2: Finance hasn't confirmed which tax fields they need.
    1: Can you chase finance on that?
    2: I'll chase them tomorrow.
    3: Without that I can't finish, so it's the blocker.
    1: Noted. What about the old billing job that keeps timing out?
    3: It runs nightly and fails maybe once a week. Somebody needs to look at it properly.
    1: Agreed, it needs looking at. I don't have anyone free right now.
    2: Onboarding. The drop off is at the invite step.
    3: People don't want to invite colleagues before they've tried it.
    2: We could make that step skippable.
    1: Do that. Make the invite step skippable.
    3: I can do that one, it's small.
    2: I'd also like to run five user interviews about onboarding.
    1: Go ahead. Set them up.
    2: I'll recruit the participants this month.
    1: Someone mentioned dark mode.
    3: Please no, not this quarter.
    1: Fine, parked.
    2: Last one, the quarterly update to the board.
    1: I'll write that. I need numbers from both of you by the twenty fifth.
    3: Sure.
    2: Okay.
"""

_SMALL_TALK = """
    2: Did you have a good weekend, by the way?
    3: Not bad. We went walking and got completely rained on.
    1: The forecast said sunshine all day.
    3: The forecast lied.
    2: It always does up there. We stayed in and watched films.
    1: Anything good?
    2: An old heist one. Holds up surprisingly well.
    3: I should watch more films. I only ever half watch things.
    1: Same. Right, where were we.
    2: You were going to move us along.
    1: I was. Okay.
"""

_ARCHITECTURE = """
    3: While we're here, a word on how the reporting pages load.
    2: They're slow. The dashboard takes eight seconds for the large accounts.
    3: It recalculates every total on each visit.
    1: What are the choices?
    3: Cache the totals, or precompute them every hour.
    2: Hourly means the numbers can be stale.
    1: Customers look at it once a day. Stale by an hour is fine.
    3: Then precompute hourly.
    1: Yes, precompute hourly.
    3: I'll measure the current load times first so we can compare.
    2: And we should tell support the numbers will lag by up to an hour.
    1: Can you do that once it ships?
    2: Sure.
    3: There's also the question of whether we keep the old export endpoint.
    2: Some scripts still call it.
    3: I don't know how many.
    1: Leave it open until we know.
"""

QUARTER = Meeting(
    id="quarter",
    group="test",
    # Long, with chatter in the middle, which is where to-dos get lost.
    lines=_lines(_ROADMAP_TALK + _SMALL_TALK * 3 + _ARCHITECTURE + _SMALL_TALK * 2),
    todos=[
        Todo([["typo"], ["plan"]], "Speaker 3"),
        Todo(
            [["tell", "inform", "communicat", "update"], ["customer", "five"]],
            "Speaker 2",
        ),
        Todo([["finance", "tax"]], "Speaker 2"),
        Todo([["billing job", "timeout", "timing out", "nightly"]], ""),
        Todo([["invite"], ["skip"]], "Speaker 3"),
        Todo([["interview", "participant"]], "Speaker 2"),
        Todo([["board"]], "Speaker 1"),
        # Not just "number": telling support the numbers will lag is another to-do.
        Todo([["number"], ["send", "give", "provide", "share", "25", "fifth"]], "Speaker 2"),
        Todo([["load", "performance"], ["measure", "baseline", "record"]], "Speaker 3"),
        Todo([["support"]], "Speaker 2"),
    ],
    decisions=[
        [["typo"]],
        [["scheduled export"]],
        [["skip"]],
        [["hour"]],
    ],
    decision_traps=[[["dark mode"], ["will build", "to build", "add dark"]]],
    todo_traps=[[["dark mode"]]],
)

BAKERY = Meeting(
    id="bakery",
    group="new",
    lines=_lines("""
    1: Right, the second shop. We get the keys on Monday.
    2: The oven people can only install on the ninth.
    1: Then the ninth it is. What about the counter?
    3: The joiner quoted two thousand one hundred. I think that's fair.
    1: Yes, go with the joiner.
    3: I'll confirm with him this afternoon.
    2: The card machine for the new till hasn't been ordered.
    1: That has to happen before we open. Who's got time?
    2: Not me this week.
    3: Not me either.
    1: Okay, leave it hanging for now, but it needs ordering.
    2: Opening date. I had said the first of May.
    1: The hygiene inspection might not be done by then.
    3: Fifteenth would be safer.
    1: Fifteenth of May. Agreed?
    2: Agreed.
    1: Can you book the inspection, Speaker 2?
    2: Yes, I'll ring the council tomorrow.
    3: Should we do a loyalty card?
    2: Paper ones get lost. An app is too much money.
    1: Let's not bother with a loyalty scheme at launch.
    3: We do need two more people on the counter.
    1: I'll write the job post tonight.
    3: And someone has to train them on the coffee machine.
    1: True. No idea who yet.
    2: The flour supplier wants an updated standing order for two shops.
    3: I'll work out the quantities and send it to them.
    1: Oh, and the sign. Did the sign get ordered?
    2: Done last week, it's being made.
    1: Brilliant.
    """),
    todos=[
        Todo([["joiner", "counter"]], "Speaker 3"),
        Todo([["card machine", "card reader", "payment terminal", "card terminal"]], ""),
        Todo([["inspection", "council"]], "Speaker 2"),
        Todo([["job", "advert", "vacanc", "recruit", "hiring"]], "Speaker 1"),
        Todo([["train"]], ""),
        Todo([["flour", "standing order", "supplier"]], "Speaker 3"),
    ],
    decisions=[
        [["joiner"]],
        [["15", "fifteenth"]],
        [["loyalty"]],
    ],
    decision_traps=[[["1 may", "1st of may", "first of may", "may 1st"], ["will open", "opening date is", "opens on", "set for"]]],
    todo_traps=[[["loyalty"]], [["order the sign", "ordering the sign", "order a sign"]]],
)

SCHOOL = Meeting(
    id="school",
    group="new",
    lines=_lines("""
    1: The summer fair. Six weeks away.
    2: Last year we ran out of change by two o'clock.
    1: Can you get a bigger float from the bank this time?
    2: Yes, I'll sort that.
    3: The field's booked, but the council licence for the raffle isn't applied for.
    1: Does anyone know how?
    3: Not really. It does need doing though, or we can't sell tickets.
    1: We'll have to find someone.
    2: Bouncy castle. Same company as before?
    3: They've gone bust. There's another one in town, a bit dearer.
    1: Book the new one. Speaker 3, is that you?
    3: Fine, I'll book it.
    2: What about a dog show?
    1: The head said no dogs on the field. So that's out.
    3: Food. Burgers or a food van?
    2: A van means no washing up and no volunteers on a grill.
    1: Food van, then.
    2: I know a man with a pizza van. I'll message him.
    1: Volunteers. We need a rota.
    3: Somebody has to draw it up.
    2: I would, but I did it the last two years.
    1: Let's not pin it on anyone today.
    1: I'll email the parents asking for cake donations on Friday.
    3: Should we move it to Sunday? 
    2: Church clashes.
    1: Keep it on Saturday.
    3: The first aider from last year, are they coming?
    1: I don't know. I'll check with them.
    2: And the posters, can you do those, Speaker 3?
    3: Honestly no, I haven't got time.
    1: Okay. Posters still need doing, then.
    2: Ask me again if nobody steps up, but don't put me down.
    """),
    todos=[
        Todo([["float", "change", "bank"]], "Speaker 2"),
        Todo([["licen", "raffle"]], ""),
        Todo([["bouncy", "castle"]], "Speaker 3"),
        Todo([["pizza", "van"]], "Speaker 2"),
        Todo([["rota", "schedule"]], ""),
        Todo([["cake", "parents"]], "Speaker 1"),
        Todo([["first aid"]], "Speaker 1"),
        Todo([["poster"]], ""),
    ],
    decisions=[
        [["bouncy", "castle"]],
        [["van"]],
        [["saturday"]],
    ],
    decision_traps=[[["dog show"], ["will be held", "will include", "will have", "to hold a", "to run a"]]],
    todo_traps=[[["dog show"]]],
)

DATA = Meeting(
    id="warehouse",
    group="new",
    lines=_lines("""
    1: The warehouse scanners. Where are we?
    2: Twelve of the twenty are dropping off the network near bay four.
    3: It's the access point. There's only one for that whole end.
    1: Fix?
    3: A second access point. I can install it Thursday if one's ordered.
    1: Speaker 2, order it today?
    2: Will do.
    3: The firmware on the scanners is also two versions behind.
    2: Updating them takes an hour each.
    1: Do we need to?
    3: Probably, but not before the stock count. Park it until July.
    1: Fine, no firmware updates before the count.
    2: The stock count itself. We said the twenty eighth.
    1: Finance want it on the thirtieth now, month end.
    2: Thirtieth it is.
    3: Who's writing the count instructions for the temps?
    1: Hm. That needs doing and I'm not volunteering.
    2: Nor me.
    1: Okay, it's open.
    2: I'll ask the agency for six temps.
    3: The label printer in goods-in keeps jamming.
    1: Someone should call the supplier about it.
    3: Yeah.
    1: I'll tell the night shift about the new count date.
    2: One small thing, I'll note down the bay four fault in the log so we have it.
    1: Good. Could we switch to RFID tags at some point?
    3: Nice idea, very expensive. Not this year.
    1: Agreed.
    2: The fire exit by bay two is half blocked with pallets.
    3: I'll move them now, after this.
    """),
    todos=[
        Todo([["access point"], ["order", "buy", "purchase"]], "Speaker 2"),
        Todo([["install"]], "Speaker 3"),
        Todo([["instruction", "guide"]], ""),
        Todo([["temp", "agency"], ["ask", "request", "book", "arrange", "hire", "six", "contact"]], "Speaker 2"),
        Todo([["printer", "supplier"]], ""),
        Todo([["night"]], "Speaker 1"),
        Todo([["log", "record", "note"], ["fault", "bay four", "bay 4", "issue"]], "Speaker 2"),
        Todo([["pallet", "fire exit"]], "Speaker 3"),
    ],
    decisions=[
        [["access point"]],
        [["firmware"]],
        [["30", "thirtieth", "month end", "month-end"]],
    ],
    decision_traps=[[["rfid"], ["will switch", "will adopt", "decided to switch", "will move to"]]],
    todo_traps=[[["rfid"]], [["firmware"]]],
)

CLINIC = Meeting(
    id="clinic",
    group="new",
    lines=_lines("""
    1: Missed appointments are up again. Fourteen percent last month.
    2: The text reminders only go out the day before.
    3: Two days before would give people time to cancel.
    1: Let's do two days before and again on the morning.
    2: I can change the reminder settings, that's easy.
    1: Please. The cancellation line, does anyone answer it?
    3: It goes to voicemail after five and nobody checks it until lunch.
    1: From Monday reception checks it first thing. Everyone happy?
    3: Yes.
    2: Yes.
    3: I'll let reception know.
    1: Should we charge for missed appointments?
    2: We'd lose patients and the admin isn't worth it.
    1: No charge, then. 
    3: The leaflet in the waiting room still has the old phone number.
    1: That needs reprinting. I don't mind who.
    2: Noted.
    1: The flu clinic dates. Have the vaccines been ordered?
    3: Ordered in March.
    1: Good. We do need to publish the dates on the website.
    2: I haven't got the login.
    3: Nor me. Someone will have to chase that.
    1: Right.
    1: I'll pull the missed appointment figures again in six weeks so we can see if it worked.
    2: And the new physio starts on the third. She'll need a room.
    3: I'll sort out the room rota.
    1: Could you also find out what the reminder texts cost, Speaker 2? Twice as many means twice the bill.
    2: Sure, I'll check.
    """),
    todos=[
        Todo([["reminder"], ["setting", "change", "update", "configur", "schedule", "adjust", "two days"]], "Speaker 2"),
        Todo([["reception"]], "Speaker 3"),
        Todo([["leaflet", "reprint"]], ""),
        Todo([["website", "login", "publish"]], ""),
        Todo([["missed", "figure", "attendance", "did not attend", "no-show"]], "Speaker 1"),
        Todo([["room"]], "Speaker 3"),
        Todo([["cost", "price", "bill"]], "Speaker 2"),
    ],
    decisions=[
        [["two days", "2 days"]],
        [["voicemail", "cancellation", "first thing"]],
        [["charg", "fee"]],
    ],
    decision_traps=[],
    todo_traps=[[["order the vaccine", "order vaccine", "ordering vaccine"]], [["introduce a charge", "implement a charge"]]],
)

_CHAT = """
    2: Did anyone else get stuck behind that tractor this morning?
    1: Twenty minutes. I nearly turned round.
    3: I came on the train. It was on time, for once.
    2: Mark the calendar.
    3: The coffee on board was terrible, though.
    1: It always is. Right, sorry, carry on.
"""

_FESTIVAL_A = """
    1: Festival planning. Tickets first.
    2: We've sold six hundred of a thousand.
    1: Good for this stage. Price rise?
    3: We said it would go up on the first of June.
    1: Let's bring that forward to the fifteenth of May.
    2: Okay, fifteenth of May.
    2: I'll update the ticket page with the new price.
    1: The headline act wants half the fee up front.
    3: We can't without the grant money.
    1: Has the grant report gone in? They won't pay until it has.
    3: Not written. Someone has to, and soon.
    2: It's not mine.
    1: I know. We'll work out who.
    1: I'll ring the act's agent and ask for thirty percent instead.
    3: Toilets. Last year was grim.
    2: Double them.
    1: Agreed, twice as many toilets.
    3: I'll get a quote from the hire firm.
"""

_FESTIVAL_B = """
    1: Site safety next.
    3: The insurer wants the updated risk assessment.
    1: Can you do that, Speaker 3?
    3: Yes, by the end of the month.
    2: Parking. The farmer next door offered his lower field.
    1: Is it free?
    2: He wants a donation to the village hall.
    1: Fine, we'll take the lower field.
    2: I'll thank him and confirm.
    1: It'll need signs from the main road. Who's making them is anyone's guess.
    3: There was talk of a second stage.
    2: We can't staff it.
    1: No second stage this year.
    3: Water points. The environmental people require two.
    1: Somebody needs to find out where the mains tap is on that field.
    2: Yeah.
    1: The volunteer briefing pack from last year is out of date.
    2: I can revise it once the site map's done.
    3: The site map is mine, I'll have it next week.
    1: And I'll send round the minutes tonight.
"""

FESTIVAL = Meeting(
    id="festival",
    group="new",
    lines=_lines(_FESTIVAL_A + _CHAT * 6 + _FESTIVAL_B + _CHAT * 4),
    todos=[
        Todo([["ticket"], ["page", "price", "website", "update"]], "Speaker 2"),
        Todo([["grant"]], ""),
        Todo([["agent", "30", "thirty", "deposit", "upfront", "up-front", "up front"]], "Speaker 1"),
        Todo([["toilet"]], "Speaker 3"),
        Todo([["risk assessment"]], "Speaker 3"),
        Todo([["farmer", "field", "parking"]], "Speaker 2"),
        Todo([["sign"]], ""),
        Todo([["tap", "water"]], ""),
        Todo([["briefing", "pack"]], "Speaker 2"),
        Todo([["site map"]], "Speaker 3"),
        Todo([["minutes"]], "Speaker 1"),
    ],
    decisions=[
        [["15", "fifteenth"]],
        [["toilet"]],
        [["field"]],
        [["second stage"]],
    ],
    decision_traps=[],
    todo_traps=[[["second stage"]]],
)

MEETINGS = [
    LAUNCH,
    OFFSITE,
    INCIDENT,
    HIRING,
    QUARTER,
    BAKERY,
    SCHOOL,
    DATA,
    CLINIC,
    FESTIVAL,
]
