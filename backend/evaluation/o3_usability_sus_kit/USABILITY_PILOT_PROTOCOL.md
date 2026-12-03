# herewego O3 usability pilot

## Prepare the session

1. Recruit adult travelers aged 18 or older who have searched for accommodation.
   Use the same Android build, backend and task prompts throughout the pilot.
   Note the build, device model, network and session date in the facilitator log.
2. Reset the study device's app state before each session. Prepare a hotel
   signboard photo cleared for study use and a printed copy for the camera.
   Verify test access to a hotel with review evidence and a provider link.
   Preselect future travel dates for two adults and one room.
3. Explain that this is a voluntary capstone study of the app. Obtain consent
   before starting. Participation can stop at any time and tasks can be skipped.
   Use a participant code and discuss withdrawal and the institution-approved
   retention deadline before starting. Explain who can access the records.
4. Use guest entry and the supplied image. Explain that the app sends search
   queries and selected images to its backend, that image analysis can use Google
   Cloud Vision, and that external search or provider websites have their own
   privacy practices. Ask participants to avoid personal images, account details,
   real trip plans, payment information and bookings. Use a restricted study
   location for anonymized observations and keep consent records separately.
   Clear local app data on the study device after each session.

## Run the five tasks

Read each prompt without showing how to complete it. Start timing at the prompt
and stop at completion, abandonment, or the same pre-agreed time limit for
everyone. Record elapsed seconds, completed or incomplete, any hints given,
errors, and brief de-identified notes per task. Record external outages so they
can be reported separately. Count a task as complete when its observable
criterion is met and record any assistance.

| Task | Prompt | Observe for completion |
| --- | --- | --- |
| 1. Onboarding and guest entry | Start the app as a first-time visitor and get to the main screen as a guest. | Participant finishes onboarding and reaches the main screen using guest entry. |
| 2. Text search and stay-quality filters | Find Grand Hyatt Kuala Lumpur using `Grand Hyat KL`. Apply Clean Rooms and Non-Smoking. | Participant applies both filters and opens the matching hotel. |
| 3. Camera or gallery search | Use the camera or Gallery to identify the hotel in the supplied signboard image. | Participant selects or captures the study image and confirms the correct candidate. Record which input was used. |
| 4. Offer comparison and external redirect | Compare offers for the supplied dates and party size. Choose a provider and review the handoff message. | Participant identifies a shown rate or availability message, then confirms opening the provider or search handoff. Stop at the external landing page. |
| 5. AI review insights and evidence sheet | Open Review insights and find evidence for one aspect. | Participant opens **View Review Evidence**, locates a quoted excerpt with its attribution, and describes which aspect and sentiment it supports. |

## Collect and score SUS

1. Immediately after the task session and before any debrief, give the
   participant the original 10-item SUS form. Keep its order and wording.
   Ask the participant to answer about herewego using 1 for strongly disagree
   through 5 for strongly agree. Use the numbered items on the original form
   as `q1` through `q10`. [Brooke (1996), original SUS form](https://germanupa.de/sites/default/files/2021-12/brooke1996sus.pdf#page=4).
2. Copy [the header-only CSV](sus_responses_template.csv) into the restricted
   study location. Enter one row for each participant who supplied all 10
   responses, using a unique study code, the ten ratings, and the count of
   completed tasks (0–5). The `notes` column may be empty. Keep a separate
   count and reasons where known for incomplete or withdrawn questionnaires.
   Preserve missing ratings as missing in the study records.
3. Run from `backend/`, substituting the private CSV path.

   ```sh
   .venv/bin/python evaluation/o3_usability_sus_kit/score_sus.py /path/to/sus_responses.csv
   ```

Report participant count, mean SUS, sample SD, minimum, maximum, and the
two-sided 95% Student t interval for the mean. Sample SD and the interval are
unavailable with one participant. Judge the **SUS ≥ 70.0** target by the sample
mean and report the interval and task outcomes alongside that decision. Share
only aggregate scores and de-identified observations.
