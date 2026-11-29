"""Synthetic emails: Academic, Professional, Personal.

All people, organisations and addresses are fictional. Addresses use the
reserved ".example" top-level domain so they can never be real.
The mailbox owner is a fictional BTech student, Aditya Verma.
"""
from .base import mk

ACADEMIC = [
    mk("Academic", "High", False,
       "Prof. Meera Nair <meera.nair@riverton-tech.example>",
       "Reminder: DBMS Assignment 3 due 3 December",
       """Dear students,

This is a reminder that Assignment 3 (normalization and transaction management) is due on 3 December at 11:59 PM through the course portal. Late submissions lose 10% per day.

Regards,
Prof. Nair""",
       "deadline"),

    mk("Academic", "High", True,
       "Dr. Sandeep Kulkarni <sandeep.kulkarni@riverton-tech.example>",
       "Project progress report - need details before our meeting",
       """Hi Aditya,

I went through the repository you shared last week and I have a few concerns I would like you to address in writing before we meet on Monday.

First, the evaluation section of your report is still empty. Please tell me which dataset you plan to use, how many samples, and which metrics you will report. I do not want to see only accuracy; for an imbalanced problem I expect precision, recall and F1 per class.

Second, you mentioned using an external API for the model. Please explain how you will handle rate limits and failures, and what happens to the pipeline when the API returns malformed output. A short paragraph on error handling in the report will be enough, but I want to see that you have thought about it.

Third, the architecture diagram you submitted mixes the data layer and the user interface. Please redraw it with clear layers and send me the updated version.

Finally, list the three biggest risks you see in the project and what you will do about each. Please reply with all of this by Sunday evening so I can read it before we meet.

Regards,
Dr. Kulkarni""",
       "detailed deadline"),

    mk("Academic", "Medium", False,
       "Examination Cell <exams@riverton-tech.example>",
       "End-semester examination timetable published",
       """The timetable for the end-semester examinations (December session) is now available on the student portal under Examinations > Schedule. Students should check their individual slots and report any clashes to the examination cell within one week.

Examination Cell
Riverton Institute of Technology""",
       ""),

    mk("Academic", "High", True,
       "Registrar Office <registrar@riverton-tech.example>",
       "Fee hold on your account - exam hall ticket blocked",
       """Dear Aditya Verma (Roll No. 21CS047),

A pending fee balance has placed a hold on your student account. Hall tickets for the end-semester exams will not be released to accounts with a hold. Please clear the balance or contact the accounts section before 12:00 noon tomorrow so the hold can be lifted in time for hall ticket generation.

If you believe this is an error, reply to this email with your payment receipt.

Registrar Office""",
       "urgent deadline", alt="Financial"),

    mk("Academic", "Medium", True,
       "Neha Iyer <neha.iyer@riverton-tech.example>",
       "Lab 6 - which version of the manual?",
       """Hi Aditya, I'm the TA for the OS lab. Some students have the old manual for Lab 6 (the one with the semaphore question). Can you confirm which version you used so I can grade consistently? Thanks!""",
       ""),

    mk("Academic", "High", True,
       "Prof. Arvind Rao <arvind.rao@riverton-tech.example>",
       "Peer review request: workshop paper on federated learning",
       """Dear Aditya,

I am on the programme committee for a student workshop and I would like you to help me review one submission. It is a six-page paper on communication-efficient federated learning. You do not need to judge the novelty in depth; I mainly want your view on whether the experiments are described clearly enough to be reproduced, and whether the baselines are fair.

Could you please let me know by Thursday whether you can take this on? If yes, I will forward the paper and a short review form. The review itself would be due in about ten days.

Thank you,
Arvind Rao""",
       "deadline"),

    mk("Academic", "Low", False,
       "Computer Science Department <cs-events@riverton-tech.example>",
       "Guest lecture: Observability in modern software systems",
       """The department is hosting a guest lecture on observability and incident response by an industry speaker. It will be held in Seminar Hall B on 4 December at 3:00 PM. Attendance is optional and open to all semesters. No registration is required.""",
       ""),

    mk("Academic", "Medium", False,
       "Student Portal <portal@riverton-tech.example>",
       "Internal assessment marks updated: Operating Systems",
       """Your internal assessment marks for Operating Systems (CS401) have been updated. Log in to the student portal and open Results > Internal Marks to view them. Queries about marks must be raised with the course instructor within five working days.

This is an automated message. Please do not reply.""",
       "", alt="Notifications"),

    mk("Academic", "High", True,
       "Scholarship Cell <scholarships@riverton-tech.example>",
       "Merit scholarship renewal - documents required by 8 December",
       """Dear Aditya,

Your merit scholarship is due for renewal this semester. To process it we need a scanned copy of your latest marksheet and a signed undertaking form (attached to this email). Please send both to this address by 8 December. Incomplete applications cannot be forwarded to the trust.

Scholarship Cell""",
       "deadline", alt="Financial"),

    mk("Academic", "Low", True,
       "rahul <rahul.sethi@riverton-tech.example>",
       "notes for unit 4??",
       """bro do u have the compiler design unit 4 notes? i missed the last 2 lectures. can u send pic or pdf whichever""",
       ""),

    mk("Academic", "Critical", True,
       "Prof. Meera Nair <meera.nair@riverton-tech.example>",
       "Viva rescheduled to TOMORROW 9:30 AM - confirm immediately",
       """Aditya,

Because the external examiner has to travel on Thursday, the project viva for your batch has been moved to tomorrow at 9:30 AM in Room 312. Students who are absent will not get another slot this semester.

Please confirm by replying to this email tonight that you can attend, and bring a printed copy of your report.

Prof. Nair""",
       "urgent deadline"),

    mk("Academic", "Medium", False,
       "Central Library <library@riverton-tech.example>",
       "Recall notice: book you borrowed has been requested",
       """The book "Operating System Concepts" (accession no. 48213) that you borrowed has been requested by another member. Please return it to the circulation desk by 5 December. You will not be charged a fine if it is returned by that date.""",
       "deadline", alt="Notifications"),

    mk("Academic", "High", True,
       "Dr. Sandeep Kulkarni <sandeep.kulkarni@riverton-tech.example>",
       "Feedback on thesis draft chapters 1-3 and next steps",
       """Dear Aditya,

I finished reading chapters 1 to 3 of your draft. The writing is clear and the problem statement is much sharper than in the proposal. Here is my feedback, in order of importance.

1. Chapter 2 (Literature review) lists papers but does not compare them. Please add a table that compares at least eight approaches along the same dimensions: data used, model type, evaluation method, and limitations. Then end the chapter with a paragraph that explains the gap your work addresses.

2. In Chapter 3 you describe the system as "scalable" in several places. Either support this with a measurement or remove the claim. A simple experiment showing processing time against the number of emails would be sufficient.

3. The ethics and privacy discussion is currently one paragraph. Since you handle email content, expand it: what data is stored, for how long, who can access it, and what the risks of wrong automated replies are.

4. Several figures are low resolution and lack captions. Please fix these.

5. The references are inconsistent. Pick one citation style and apply it everywhere.

Please send a revised version of these three chapters by 15 December and propose two times next week when we can discuss it. After that we can start on the results chapter.

Regards,
Dr. Kulkarni""",
       "detailed deadline"),

    mk("Academic", "Medium", False,
       "Academic Section <academics@riverton-tech.example>",
       "Open elective registration closes 2 December",
       """Registration for the open electives for the next semester is open on the portal and closes on 2 December at 5:00 PM. Seats are allotted on a first-come basis. Students who do not register will be assigned an elective by the department.""",
       "deadline"),
    mk("Academic", "Critical", True,
       "Project Cell <projects@riverton-tech.example>",
       "Submission portal closes at 6 PM today - your upload is INCOMPLETE",
       """Dear Aditya Verma,

Our system shows that your final-year project upload (Group 14) is incomplete: the source code archive is missing. The portal closes at 6:00 PM today and no extension can be granted after that. Projects without code are not evaluated.

If you are facing a technical problem, reply immediately with a description and we will try to help before the deadline.

Project Cell""",
       "urgent deadline"),
]

PROFESSIONAL = [
    mk("Professional", "High", True,
       "Kavita Rao <kavita.rao@lumenlabs.example>",
       "Status of ticket LL-482 (payments API) by EOD?",
       """Hi Aditya, the client demo is on Friday morning and I need to know where we are with the payments API integration (LL-482). Can you send me a quick status by end of day today and flag anything that might block us?""",
       "urgent deadline"),

    mk("Professional", "Critical", True,
       "Sameer Joshi <sameer.joshi@lumenlabs.example>",
       "PROD DOWN - login failing for all users, need you on the call",
       """Aditya, production login has been failing since 10:40. Error rate is 100% on the auth service. I think the last deploy broke the token refresh but I can't confirm. Please join the incident call now. Link: https://meet.lumenlabs.example/incident-77""",
       "urgent"),

    mk("Professional", "Medium", True,
       "Priya Menon <priya.menon@lumenlabs.example>",
       "Invitation: Weekly engineering sync (Thursdays 4 PM)",
       """Hi all, I've set up a recurring engineering sync every Thursday at 4 PM. Agenda is shared in the calendar invite. Please accept or decline so I know who's coming.""",
       ""),

    mk("Professional", "Medium", True,
       "Rohit Banerjee <rohit.banerjee@talentbridge.example>",
       "Exciting backend opportunity - are you open to a chat?",
       """Hello Aditya,

I came across your profile and your work on data pipelines caught my attention. One of our clients, a fast-growing fintech company, is looking for a backend engineer to join from next summer. The role offers a strong learning environment and a competitive package.

Would you be open to a 15 minute call this week? Happy to share the job description first.

Best regards,
Rohit Banerjee
Senior Talent Partner, TalentBridge""",
       "", alt="Promotional"),

    mk("Professional", "Low", False,
       "HR Team <hr@lumenlabs.example>",
       "Updated leave policy effective 1 January",
       """Dear team, please find the updated leave and holiday policy attached. The main changes are the carry-forward limit and the process for applying for half-day leave. No action is needed unless you have questions, in which case contact HR.""",
       ""),

    mk("Professional", "High", True,
       "Ananya Desai <ananya.desai@brightpath-client.example>",
       "Feedback on the prototype - several points to discuss",
       """Hi Aditya,

Thank you for sharing the prototype. We spent a couple of hours going through it as a team and overall the direction is what we hoped for. We do have several points that we would like you to respond to before the next iteration.

1. The dashboard takes noticeably long to load when more than 500 records are selected. Can you tell us what is causing this and how you plan to fix it?
2. The export function produces CSV files where dates appear in two different formats. Our finance team needs one consistent format.
3. We would like role-based access: managers should see all projects, while contributors see only their own. Is this feasible within the current timeline, and what would it cost in effort?
4. The search currently ignores accents, which matters for some of our customers' names.
5. The colour scheme does not meet our accessibility guidelines for contrast. We can send you the guidelines.
6. Please explain how you store uploaded documents and who can access them. Our legal team will ask.

We know this is a long list. Please reply with your thoughts on each point, and a rough estimate of the effort, so we can prioritise in our meeting next Wednesday.

Kind regards,
Ananya Desai
Product Lead, BrightPath""",
       "detailed"),

    mk("Professional", "High", True,
       "Kavita Rao <kavita.rao@lumenlabs.example>",
       "Internship extension - please sign by 10 December",
       """Hi Aditya,

Good news: we'd like to extend your internship by three months, with a revised stipend. The extension letter is attached. Please review, sign and send it back by 10 December so HR can finalise the paperwork. Let me know if you have any questions about the terms.

Kavita""",
       "deadline"),

    mk("Professional", "Medium", True,
       "Mohan Pillai <mohan.pillai@cloudstack-vendor.example>",
       "Following up on our quotation for the staging servers",
       """Dear Aditya, I'm following up on the quotation we sent on 18 November for the staging environment. Please let us know whether you would like to proceed or need any changes to the configuration. Our current pricing is valid until the end of this month.""",
       ""),

    mk("Professional", "Low", False,
       "Sameer Joshi <sameer.joshi@lumenlabs.example>",
       "FYI - new onboarding doc",
       """fyi, I wrote up the setup steps for the new dev environment and put them here: https://docs.lumenlabs.example/onboarding. no need to reply, just use it if it helps.""",
       ""),

    mk("Professional", "Medium", True,
       "Priya Menon <priya.menon@lumenlabs.example>",
       "Scheduling your mid-internship review",
       """Hi Aditya, it's time for your mid-internship review. Could you suggest two slots next week that work for you? It will take about 30 minutes, and Kavita will join as well.""",
       ""),

    mk("Professional", "Medium", True,
       "Dev Malhotra <dev.malhotra@lumenlabs.example>",
       "Code review: PR #213 retry logic",
       """can you take a look at PR #213 when you get a chance? its the retry/backoff change for the webhook sender. mostly want a second pair of eyes on the exponential backoff part""",
       ""),

    mk("Professional", "Low", False,
       "Ananya Desai <ananya.desai@brightpath-client.example>",
       "Thanks for the quick turnaround!",
       """Just wanted to say thanks, the fixes you pushed yesterday worked perfectly and the team is happy. No reply needed, enjoy your weekend!""",
       ""),

    mk("Professional", "Medium", True,
       "Priya Menon <priya.menon@lumenlabs.example>",
       "Sprint demo prep + team lunch on Friday",
       """Hey everyone! Two things. One, the sprint demo is next Tuesday and each of you needs to send me your 2-slide summary by Monday noon. Two, we are doing a team lunch on Friday to celebrate the release. Please tell me about any food preferences by Wednesday so I can book the place.""",
       "deadline", alt="Social"),

    mk("Professional", "Medium", True,
       "Dr. Neelam Chauhan <neelam.chauhan@lumenlabs.example>",
       "Re: reference letter for your masters applications",
       """Hello Aditya, I'm happy to write a reference for your masters applications. Please send me your CV, a short statement of purpose and the list of universities with their deadlines. I will need about two weeks per batch of letters.""",
       "", alt="Academic"),
    mk("Professional", "Critical", True,
       "Security Team <security@lumenlabs.example>",
       "ACTION NEEDED NOW: API key found in public repo you pushed",
       """Aditya, our scanner found a live production API key in commit 9f3ac1 of your public fork (lumen-api-demo). Anyone can see it. Please make the repo private right now and tell us as soon as you've done it so we can rotate the key. Do not delete the commit history before we confirm, we need it for the audit.""",
       "urgent"),

    mk("Professional", "High", True,
       "Kavita Rao <kavita.rao@lumenlabs.example>",
       "Design proposal for the notification service - questions",
       """Hi Aditya,

As discussed in standup, I would like you to write a short design proposal for the new notification service. It will be reviewed by the whole backend team next Friday, so please keep it practical rather than academic. I want your answers to the following, in your own words.

What are the main components, and how do they communicate? Please include a diagram, even a rough one is fine. How will you guarantee that a notification is not sent twice if a worker crashes halfway? What happens when the email provider is down for an hour: do we queue, drop or fall back to another channel? How will users be able to set their preferences, such as quiet hours or opting out of marketing messages? And how will we measure whether the service is healthy, meaning which metrics and alerts would you add?

Also, please mention what you would deliberately leave out of the first version, and why. People tend to forget this part but it matters a lot for the schedule. I would like a first draft by Wednesday so that I can give feedback before the review.

Thanks,
Kavita""",
       "detailed deadline"),
]

PERSONAL = [
    mk("Personal", "Medium", True,
       "Mom <sunita.verma@homemail.example>",
       "When are you coming home?",
       """Beta, your father and I were wondering when you are planning to come home for the winter break. Your aunt is visiting and would love to see you. Also are you eating properly? Call me when you are free.""",
       ""),

    mk("Personal", "Low", True,
       "Karan Shah <karan.shah@mailbox.example>",
       "weekend plan?",
       """yo are u free this sat? thinking of going to the new go-karting place near the highway, 4-5 of us. let me know""",
       ""),

    mk("Personal", "Medium", True,
       "Meenal Verma <meenal.verma@homemail.example>",
       "Priya didi's wedding - please confirm by 12 Dec",
       """Hi Aditya,

The wedding is on 20 January and the family is finalising the guest count. Could you please let us know by 12 December whether you will attend and if you will be coming alone? There's a block of rooms booked at the hotel, and we need to know how many to keep for relatives from your side.

Also, the sangeet will be the night before. Everyone is asked to prepare a small performance, so start thinking!

Love,
Meenal""",
       "deadline", alt="Social"),

    mk("Personal", "High", True,
       "Mr. Gupta <gupta.properties@pgstay.example>",
       "Plumber coming tomorrow 10 AM - someone must be home",
       """Aditya ji, the plumber will visit tomorrow at 10 AM to fix the leakage in your bathroom. Someone must be in the room to let him in. If you have a class then, please leave the key with the security guard and tell me.""",
       "deadline"),

    mk("Personal", "Low", True,
       "Dad <rajesh.verma@homemail.example>",
       "Help with train tickets",
       """Aditya, can you please book the tickets for me and your mother for the 14th? The IRCTC site is confusing. Sleeper is fine, lower berths if available.""",
       ""),

    mk("Personal", "Low", True,
       "Ishaan Kapoor <ishaan.kapoor@mailbox.example>",
       "Long overdue catch-up (it's been two years!)",
       """Hey Aditya,

I can't believe how long it's been since we last talked. I was going through old school photos last weekend and found the one from the science exhibition where your volcano project overflowed all over the principal's shoes. I'm still laughing about it.

So here is my update. After school I went to Pune for engineering (mechanical, I know, I know, you said I'd end up in computers) and I've just started my final year. I did a summer internship at an automotive company where I spent most of my time on a test rig, which was more fun than it sounds. I'm now deciding between a job offer in Chennai and applying for higher studies abroad. Honestly I have no idea which one to choose, and I'd love to hear what you think, especially since you're thinking about masters too.

I also picked up cycling and did a 100 km ride last month. My knees still hate me. Do you still play chess? I remember you beating everyone in the club.

Tell me everything: how is college, how is the internship, are you seeing anyone, do you still talk to Rahul and the others? Let's set up a video call sometime in December when we're both on break. I'll buy you a virtual coffee.

Take care,
Ishaan""",
       "detailed"),

    mk("Personal", "Low", True,
       "Meenal Verma <meenal.verma@homemail.example>",
       "Nani's birthday video call",
       """Hi, we're planning a family video call for Nani's 80th birthday on Sunday at 7 PM. Can you join? Just say yes or no so I can send the link.""",
       ""),

    mk("Personal", "High", True,
       "Tara Verma <tara.verma@campusmail.example>",
       "help!! stuck at station, phone about to die",
       """bhaiya my train got cancelled and I'm at the station, phone is at 4%. can you book me an ola/uber to the hostel ASAP?? the app isn't opening for me. please reply quickly""",
       "urgent"),

    mk("Personal", "Low", False,
       "Vikram <vikram.roommate@mailbox.example>",
       "key",
       """left the spare key under the plant pot. going home for the weekend, back sunday night""",
       ""),

    mk("Personal", "Medium", True,
       "Karan Shah <karan.shah@mailbox.example>",
       "can you lend me 5000 till next month?",
       """hey, this is awkward to ask but I'm short this month because of my laptop repair. can you lend me Rs 5000 till the 5th of next month? I'll transfer it back as soon as my stipend comes. totally fine if you can't""",
       "", alt="Financial"),

    mk("Personal", "Low", False,
       "Ishaan Kapoor <ishaan.kapoor@mailbox.example>",
       "Photos from the trip",
       """Here is the link to all the photos from the hill station trip: https://photos.mailbox.example/album/hills2026. Some of them came out really well. The group one is my favourite.""",
       ""),
    mk("Personal", "Medium", True,
       "Dad <rajesh.verma@homemail.example>",
       "Need your advice - buying a laptop for Tara",
       """Aditya,

Tara has asked us for a laptop for her first year of college, and since you understand these things much better than us, I want your help before we spend any money. Her course is design and architecture, so she will use drawing software, a bit of video editing, and of course normal study work and movies. Our budget is around Rs 70,000 but we can stretch a little if it is really worth it.

The shop in the market is pushing a gaming laptop and says it will last ten years. A colleague at my office says a thin laptop from a famous brand is better because of the screen. I do not know whom to believe. Please tell me what specifications actually matter for her work, whether she needs a dedicated graphics card, how much memory and storage is sensible, and whether the screen quality is more important than the processor. Also tell me if buying online is safer than the shop, and what to check about the warranty.

If you can, send me two or three specific models to compare. We want to buy before the sale ends, so please reply by the weekend.

Dad""",
       "detailed deadline"),
]

EMAILS = ACADEMIC + PROFESSIONAL + PERSONAL
