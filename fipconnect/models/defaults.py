"""Starting content for a new database. FIP takes corporate events only;
each service is one kind of corporate event."""

DEFAULT_SERVICES = [
    {
        "id": "svc-conference",
        "name": "Conferences & Seminars",
        "description": "Registration, stage, sound, and program flow for conferences, summits, and seminars.",
        "active": True,
    },
    {
        "id": "svc-launch",
        "name": "Product Launches",
        "description": "Reveal moments, press setups, and branded staging that put your product in the spotlight.",
        "active": True,
    },
    {
        "id": "svc-yearend",
        "name": "Year-End Parties",
        "description": "Themed nights with hosting, entertainment, and raffles that thank your whole team.",
        "active": True,
    },
    {
        "id": "svc-teambuilding",
        "name": "Team Building",
        "description": "Indoor and outdoor programs, facilitated games, and logistics for teams of any size.",
        "active": True,
    },
    {
        "id": "svc-awards",
        "name": "Awards Nights",
        "description": "Recognition programs with stage design, scripted flow, and polished award presentations.",
        "active": True,
    },
    {
        "id": "svc-anniversary",
        "name": "Company Anniversaries",
        "description": "Milestone celebrations that tell your company's story to employees, partners, and guests.",
        "active": True,
    },
]

DEFAULT_LANDING = {
    "organizer": "Flare Infinity Productions",
    "headline": "Corporate events, delivered end to end.",
    "intro": "Conferences, product launches, year-end parties, and company milestones: we plan, build, and run events for businesses.",
}
