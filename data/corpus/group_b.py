"""Synthetic emails: Financial, Promotional, Social."""
from .base import mk

FINANCIAL = [
    mk("Financial", "Low", False,
       "Northfield Bank <statements@northfield-bank.example>",
       "Your November e-statement is ready",
       """Your account statement for November (account ending 4417) is now available. Log in to net banking and open Accounts > Statements to download it. For your security we never include account details in emails.""",
       "", alt="Notifications"),

    mk("Financial", "High", False,
       "Northfield Bank Cards <cards@northfield-bank.example>",
       "Credit card payment due in 2 days",
       """Dear customer, the minimum amount due of Rs 1,250 on your card ending 8821 is payable by 29 November. Total amount due: Rs 6,480. Paying after the due date attracts a late fee and interest. Ignore this message if you have already paid.""",
       "deadline"),

    mk("Financial", "Critical", False,
       "Northfield Bank Security <alerts@northfield-bank.example>",
       "URGENT: Unusual transaction detected on your card",
       """We detected a transaction of Rs 48,900 at an online electronics merchant using your card ending 8821, which is unusual for your account. If this was you, no action is needed. If it was not you, block your card immediately from the mobile app (Cards > Block) or call the number on the back of your card. We do not ask for your PIN, OTP or password by email or phone.""",
       "urgent"),

    mk("Financial", "Low", False,
       "State Education Trust <disbursement@statetrust.example>",
       "Scholarship amount credited",
       """The scholarship amount of Rs 25,000 for the current semester has been credited to your registered bank account. Please allow 1-2 working days for it to show in your passbook.""",
       ""),

    mk("Financial", "High", False,
       "Accounts Section <accounts@riverton-tech.example>",
       "Tuition fee second instalment - last date 5 December",
       """Dear student, the second instalment of the tuition fee for the even semester is due on 5 December. A late fee of Rs 100 per day will be charged after this date. You can pay online through the fee portal or at the accounts counter between 10 AM and 3 PM. Please keep the receipt for your records.""",
       "deadline"),

    mk("Financial", "Medium", False,
       "Cloudnest Billing <billing@cloudnest.example>",
       "Invoice #CN-20931 for November",
       """Hello,

Your invoice for November is ready. Amount: $14.20 (hosting, 1 small instance). The payment will be charged automatically to your card on file on 1 December. You can download the invoice from the billing dashboard.

Thanks for using Cloudnest.""",
       ""),

    mk("Financial", "Medium", False,
       "SecureLife Insurance <renewals@securelife.example>",
       "Your health policy renews on 18 December",
       """Dear Aditya, your student health insurance policy will renew on 18 December. The renewal premium is Rs 3,200. You can pay online or set up an auto-debit. To make changes to your plan, log in to the customer portal before the renewal date.""",
       "deadline"),

    mk("Financial", "High", True,
       "Finance Team <finance@lumenlabs.example>",
       "Reimbursement claim - receipts missing",
       """Hi Aditya, we received your travel reimbursement claim for the client visit. Two of the receipts (the cab on 12 November and the lunch) are missing or unreadable. Please resend clear scans by 4 December, otherwise the claim will be rejected under policy. Let me know if you cannot find them, we may be able to accept an alternate proof.""",
       "deadline", alt="Professional"),

    mk("Financial", "Low", False,
       "Northfield Bank <noreply@northfield-bank.example>",
       "Your interest certificate for the financial year is available",
       """The interest certificate for your savings account is now available for download in net banking under Services > Tax documents.""",
       ""),

    mk("Financial", "Medium", False,
       "StreamBox <billing@streambox.example>",
       "We couldn't process your payment",
       """Hi Aditya, we were unable to charge your card for your StreamBox subscription. Your plan stays active for 3 more days. Please update your payment method in Account > Billing to avoid interruption.""",
       "deadline"),

    mk("Financial", "High", True,
       "Loan Services <loans@northfield-bank.example>",
       "Education loan - documents needed for the next disbursement",
       """Dear Mr. Verma,

Thank you for contacting us regarding the second disbursement of your education loan. To release the next instalment, our credit team needs the following, and I would like you to reply to this email confirming how and when you will send each one.

1. A bonafide certificate from the institute stating the current semester and the expected completion date. It must be on the letterhead and signed by the registrar.
2. The fee structure for the semester, with the amounts split into tuition, hostel and other charges.
3. A statement of the last six months of your co-applicant's salary account, along with the latest salary slip.
4. A passport-sized photograph and a signed copy of the revised repayment schedule, which is attached.
5. Your latest semester marksheet. Loans can only be disbursed if the academic progress criteria are met, so please also tell us if you have any backlogs and how many.

Please note that the next disbursement cycle closes on 10 December. Requests received after that will move to the January cycle. If you have difficulty obtaining any of the documents in time, please let us know now so we can suggest alternatives.

Regards,
Rekha Subramanian
Relationship Manager, Education Loans""",
       "detailed deadline"),

    mk("Financial", "Low", False,
       "PayQuick <support@payquick.example>",
       "Your refund of Rs 349 has been processed",
       """Your refund for order #44718 has been initiated and should reach your original payment method within 5-7 business days.""",
       ""),

    mk("Financial", "Medium", True,
       "Customer Care <care@payquick.example>",
       "Re: Duplicate charge complaint (ref PQ-88213)",
       """Hello Aditya, we are sorry for the trouble with the duplicate charge on your order. To investigate we need the date and time of the two transactions and a screenshot from your bank statement showing both. Please reply to this email with those details.""",
       ""),
]

PROMOTIONAL = [
    mk("Promotional", "Low", False,
       "StyleHub <deals@stylehub.example>",
       "END OF SEASON SALE - up to 70% off!",
       """Our biggest sale of the year is live! Shop jackets, sneakers and more at up to 70% off. Free delivery on orders over Rs 999. Shop now before your size sells out!""",
       ""),

    mk("Promotional", "Low", False,
       "ByteLearn <hello@bytelearn.example>",
       "Learn Python in 30 days - 50% off for students",
       """Hi Aditya,

Ready to level up your career? Our bestselling Python bootcamp is now 50% off for students. Join over 200,000 learners and get a certificate to show on LinkedIn. Offer ends Sunday.

Start learning today!""",
       "", alt="Academic"),

    mk("Promotional", "Low", False,
       "FlyEasy <offers@flyeasy.example>",
       "Fares from Rs 2,499 - winter getaways!",
       """Planning a winter break? Book now and fly to your favourite destinations from just Rs 2,499 one way. Use code WINTER26 at checkout. Seats are limited and the offer is valid on select routes only.""",
       ""),

    mk("Promotional", "Low", False,
       "Tasty Bites <promo@tastybites.example>",
       "Your free dessert is waiting",
       """It's been a while! Order from Tasty Bites this week and get a free dessert with any main course. Just show this email at the counter or use code SWEET at checkout.""",
       ""),

    mk("Promotional", "Low", False,
       "The Weekly Byte <newsletter@weeklybyte.example>",
       "This week: 5 open source tools you should know + job board",
       """Hey there,

Here's your weekly roundup: (1) a faster way to profile Python code, (2) a lightweight alternative to Docker for local testing, (3) three charting libraries compared, (4) a free book on system design, (5) a new terminal that everyone's talking about. Plus: fresh remote jobs on our job board.

You are receiving this because you subscribed on our website. Unsubscribe at any time.""",
       ""),

    mk("Promotional", "Low", False,
       "GadgetWorld <sale@gadgetworld.example>",
       "LAST 3 HOURS!!! Flash sale ends tonight",
       """HURRY! Our flash sale ends at midnight. Laptops, headphones and smartwatches at unbeatable prices. Don't miss out. Click now!!!""",
       ""),

    mk("Promotional", "Low", False,
       "Campus Cafe <hello@campuscafe.example>",
       "Student loyalty card - 10th coffee free",
       """Collect 10 stamps and your next coffee is on us! Show your student ID to earn double stamps on Wednesdays. See you soon.""",
       ""),

    mk("Promotional", "Low", False,
       "NovaPhone <launch@novaphone.example>",
       "Meet the Nova X: pre-orders open",
       """The wait is over. The Nova X features a brighter display, all-day battery and a camera that sees in the dark. Pre-order today and get a free case worth Rs 1,499. Shipping begins next month.""",
       ""),

    mk("Promotional", "Low", False,
       "CodeSprint Events <events@codesprint.example>",
       "Free webinar: Breaking into cloud careers",
       """Join our free live session on 6 December where three engineers share how they started their cloud careers. There will be a live Q&A and resume tips. Seats are limited, so reserve yours now.""",
       ""),

    mk("Promotional", "Low", False,
       "BookNest <offers@booknest.example>",
       "Because you read about algorithms...",
       """We think you'll love these: "Grokking Algorithms", "Designing Data-Intensive Applications" and "Clean Code". Buy any two and get 20% off. Offer valid till stock lasts.""",
       ""),

    mk("Promotional", "Low", False,
       "ShopSmart Rewards <rewards@shopsmart.example>",
       "You have 1,200 points expiring soon",
       """Hi Aditya, your 1,200 reward points will expire on 31 December. Redeem them for gift vouchers, free delivery or discounts on your next order. Log in to your rewards account to see what you can get.""",
       ""),
]

SOCIAL = [
    mk("Social", "Low", False,
       "Linkpoint <notify@linkpoint.example>",
       "Anjali Reddy wants to connect with you",
       """Anjali Reddy, Software Engineer at Orbit Systems, has sent you a connection request. Accept to see her profile and mutual connections.""",
       "", alt="Notifications"),

    mk("Social", "Low", False,
       "Riya Kulkarni <riya.kulkarni@campusmail.example>",
       "you were tagged in a photo",
       """hey! I tagged you in the pics from the fest. you look hilarious in the third one lol. check the folder""",
       ""),

    mk("Social", "Medium", True,
       "Coding Club <codingclub@riverton-tech.example>",
       "Hackathon team: we need one more member!",
       """Hi Aditya,

We are forming a team of four for the inter-college hackathon on 13-14 December. So far we have two backend people and a designer, and we are looking for someone comfortable with machine learning. It would be great to have you. Let us know if you are interested by Friday so we can register the team.""",
       "deadline"),

    mk("Social", "Low", True,
       "Aman Bhatia <aman.bhatia@campusmail.example>",
       "my birthday this saturday - come!",
       """Hey Aditya, I'm having a small get-together at my place this Saturday evening, around 7. Mostly the usual gang. Let me know if you can make it so I can plan the food.""",
       ""),

    mk("Social", "Low", False,
       "Riverton Alumni Association <alumni@riverton-alumni.example>",
       "Annual alumni meet - save the date",
       """Dear alumni and final year students, the annual alumni meet will be held on 28 December on campus. There will be a panel discussion, a cultural evening and dinner. Registration details will follow shortly.""",
       ""),

    mk("Social", "Low", True,
       "Sports Committee <sports@riverton-tech.example>",
       "Inter-department cricket - sign up your name",
       """The CS department needs players for the inter-department cricket tournament starting next week. Reply with your name and preferred role (batting, bowling, all-rounder) if you'd like to play. Practice is at 6 AM on the main ground.""",
       ""),

    mk("Social", "Low", True,
       "Diya Nair <diya.nair@campusmail.example>",
       "Poll: where should we do the batch reunion dinner?",
       """Hi everyone! Planning the batch dinner after exams. Options: (A) the rooftop place near campus, (B) a barbecue place in the city, (C) house party at someone's flat. Please vote by replying with A, B or C.""",
       ""),

    mk("Social", "Low", False,
       "Photo Share <noreply@photoshare.example>",
       "Karan Shah commented on your photo",
       """Karan Shah commented: "that's the best sunrise I've seen!" Tap to view the comment and reply.""",
       "", alt="Notifications"),

    mk("Social", "Medium", True,
       "Cultural Committee <cultural@riverton-tech.example>",
       "Volunteers needed for the winter fest",
       """We are looking for volunteers for stage management, registrations and hospitality during the winter fest. Each volunteer gets a certificate and activity points. If you can give two evenings next week, please reply with your availability.""",
       ""),

    mk("Social", "Low", False,
       "Orbit Open Source Community <hello@orbitoss.example>",
       "Monthly community call - recording available",
       """Missed the community call? The recording and slides are now posted on our forum. Say hello in the introductions thread if you're new here!""",
       ""),
    mk("Social", "Medium", True,
       "Siddharth Rao <siddharth.rao@riverton-tech.example>",
       "Workshop plan - need your input as a speaker",
       """Hi Aditya,

I'm the president of the coding club and we are planning a Saturday workshop on building APIs for first and second year students. Since you have real industry experience from your internship, I'd love for you to run one session. This is what I'm thinking and I'd like your honest opinion.

The workshop will be four hours, 10 AM to 2 PM, in the computer lab, which has about 40 machines. I would like your session to be about 60 minutes. Do you think it is better to do live coding from scratch, or to give them a half-built project to complete? What would you want them to install beforehand, and how do we make sure it all works on the lab computers? Many of them have never used Git, so should we spend time on that first?

I also need a title and a two-line description for the poster, and I need to know whether you need a projector, extra monitors or anything else. The poster goes out on Monday.

Please send me your thoughts when you can. It would mean a lot to the juniors.

Thanks a ton,
Siddharth""",
       "detailed deadline"),
]

EMAILS = FINANCIAL + PROMOTIONAL + SOCIAL
