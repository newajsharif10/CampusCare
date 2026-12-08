# CampusCare final demonstration

**Opening statement.** “I’ll follow one issue from the person who reports it to the person who verifies the repair. Watch the work order reference when a repair is returned.”

## Before showing the screen

Start `.\run_campuscare_demo.bat` from the project root. The default address is `http://127.0.0.1:8000/`. The submission check used port 8716. Keep the ignored local credentials file private. Prepare a small JPG, PNG or WebP of a demonstration repair that you have permission to show. A resolution requires an image. Use separate browser profiles for concurrent roles or sign out from the account menu between steps.

## Live sequence

1. **Report as `ruet_student`.** From **Report an issue**, choose Academic Building-1 (CSE Building) › Software Lab (SW Lab). For a repeatable facility-only example, leave the asset empty. Use the title *Lab demonstration — loose wall socket cover* and describe the room and symptom. Select the appropriate maintenance category and urgency. Submit. Open **My requests** and note the title and reference. At this point there is no work order.
2. **Authorize as `ruet_coordinator`.** Find that title in the incoming queue, then choose **Review & Assign**. Set the official priority, choose a date and time in the future and select `ruet_technician`. Submit **Approve & Assign Technician**. Open the work order and record its full reference.
3. **Repair as `ruet_technician`.** In **My work**, open that same issue. Select **Start Work**, then **Diagnosis & Work Details**. Enter a diagnosis and repair action that match the example. Save. Add a progress note. To illustrate a delay, use **More actions → Put On Hold**, enter the reason, then **Resume Work**. Select **Submit Resolution**, describe the result, attach the prepared image and submit for verification.
4. **Return the first attempt as `ruet_student`.** On the dashboard select **Review resolution** for this issue. Read the diagnosis, repair action and summary, then open the image. Choose **Not Fixed**, enter a specific residual symptom and select **Record verification**.
5. **Complete the second attempt as `ruet_technician`.** Reopen the order from **My work**. Point to the original reference, reopen count and retained feedback. Choose **Resume Reopened Work**. Update the repair details through the available diagnosis action, then submit a second summary and supporting image.
6. **Close as `ruet_student`.** Review the second attempt and choose **Fixed**. Open **My requests**, the request and **Maintenance History**. Identify both attempts and their decisions under the same work order. For a shorter demonstration, choose Fixed at step 4 and show the seeded reopened order separately.
7. **Show oversight as `ruet_admin`.** Open the dashboard and recent activity, then **Facilities** and **Assets**. From the account menu show **Users**, **Staff Assignments** and **Facility Coverage**. Explain how an active staff assignment connects a technician or coordinator to specific facilities.

## Ready-made checkpoints

| Where to start | Seeded example | Action to show without changing it |
|---|---|---|
| Coordinator incoming queue | Software Lab air conditioner | Open review and point to the eligible technician and native due-time input. |
| Technician assigned work | ECE department seminar projector | Open the order and identify Start Work. |
| Technician active work | Network Lab core switch | Inspect the saved diagnosis and repair actions. |
| Requester verification queue | Hall water pump vibration | Inspect the resolution snapshot and protected image link. |
| Technician reopened work | Demo substation generator | Locate the retained requester feedback and Resume Reopened Work. |

These five examples use synthetic data. Seed images are tiny PNG fixtures. Use the prepared photograph for a legible live upload. A completed rehearsal already exists in the submission database. The live sequence adds your own issue and history. Seeding preserves them. For a read-only presentation, use the checkpoints and the [captured screens](evidence/) instead.
