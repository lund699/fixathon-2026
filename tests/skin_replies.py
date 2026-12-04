"""Hand-written LLM replies for tests/test_skins.py: valid versions of tests/fixtures/sample_cv.json."""

from twin.models import CV

VARIANTS = [
    {
        "name": "Linus Ekström", "email": "l.ekstrom@mail.example", "phone": "073-555 01 10",
        "street": "Grevgatan 3", "branches": ["ICA Supermarket Hornstull", "ICA Nära Södermalm"],
        "bullets": [
            ["Handled checkout for as many as 300 shoppers each shift.", "Coached 4 newly hired staff on the till software."],
            ["Ran an evening crew of 6 cashiers.", "Shortened checkout lines 15% through a new break rota.", "Worked out schedule changes together with the staff rep."],
        ],
        "skills": ["Scheduling", "Stock counts", "Cash handling", "Customer service"],
        "free_text": "Keeps a cool head when it gets busy; weekends are no problem.",
    },
    {
        "name": "Linus Ekström", "email": "linus.e@post.example", "phone": "076-212 88 40",
        "street": "Sibyllegatan 27", "branches": ["ICA Kvantum Farsta", "ICA Maxi Haninge"],
        "bullets": [
            ["Rang up purchases for up to 300 visitors during a typical shift.", "Onboarded 4 trainees at the register."],
            ["Supervised 6 till staff during late shifts.", "Brought waiting at the registers down 15% with smarter pauses.", "Settled rota trades with the shop-floor representative."],
        ],
        "skills": ["Customer service", "Cash handling", "Stock counts", "Scheduling"],
        "free_text": "Steady in rush hours, glad to cover Saturdays and Sundays.",
    },
    {
        "name": "Linus Ekström", "email": "ekstrom.linus@inbox.example", "phone": "072-904 33 17",
        "street": "Linnégatan 41", "branches": ["ICA Nära Vasastan", "ICA Maxi Bromma"],
        "bullets": [
            ["Looked after up to 300 guests per shift at the counter.", "Showed 4 recruits how the payment terminal works."],
            ["Headed a group of 6 checkout workers at night.", "Lowered queue length 15% after redesigning pause slots.", "Arranged swapped shifts with the workplace delegate."],
        ],
        "skills": ["Stock counts", "Customer service", "Scheduling", "Cash handling"],
        "free_text": "Composed during peaks; weekend work suits me fine.",
    },
    {
        "name": "Linus Ekström", "email": "linus.ekstrom@webmail.example", "phone": "070-777 61 29",
        "street": "Storgatan 8", "branches": ["ICA Supermarket Fridhemsplan", "ICA Kvantum Solna"],
        "bullets": [
            ["Took payments from up to 300 people on each shift.", "Instructed 4 starters in using the cash register."],
            ["In charge of 6 cashiers through the evening.", "Reduced customer wait 15% by restructuring rest periods.", "Coordinated rota exchanges with the employee spokesperson."],
        ],
        "skills": ["Cash handling", "Customer service", "Scheduling", "Stock counts"],
        "free_text": "Reliable when the store fills up and open to weekend hours.",
    },
    {
        "name": "Linus Ekström", "email": "l.ekstrom@mailbox.example", "phone": "079-340 12 56",
        "street": "Strandvägen 19", "branches": ["ICA Nära Kungsholmen", "ICA Maxi Barkarby"],
        "bullets": [
            ["Processed sales for up to 300 clients a shift.", "Gave 4 new colleagues hands-on till training."],
            ["Managed 6 register staff after hours.", "Made lines 15% shorter by rethinking break planning.", "Negotiated rota changes alongside the staff liaison."],
        ],
        "skills": ["Scheduling", "Cash handling", "Customer service", "Stock counts"],
        "free_text": "Focused under pressure, available every weekend.",
    },
]


def good_version(original: CV, i: int, shift: int = 1) -> CV:
    """Variant i (0..4): every free field rewritten, merits kept, finished jobs shifted by shift months."""
    v = VARIANTS[i]
    cv = original.model_copy(deep=True)
    cv.personal.email, cv.personal.phone = v["email"], v["phone"]
    cv.personal.address.street = v["street"]
    for job, branch, bullets in zip(cv.jobs, v["branches"], v["bullets"]):
        job.employer, job.bullets = branch, bullets
        if job.end is not None:
            y, m = (int(x) for x in job.start.split("-"))
            job.start = f"{(y * 12 + m - 1 + shift) // 12:04d}-{(y * 12 + m - 1 + shift) % 12 + 1:02d}"
            y, m = (int(x) for x in job.end.split("-"))
            job.end = f"{(y * 12 + m - 1 + shift) // 12:04d}-{(y * 12 + m - 1 + shift) % 12 + 1:02d}"
    cv.skills = v["skills"]
    cv.free_text = v["free_text"]
    return cv
