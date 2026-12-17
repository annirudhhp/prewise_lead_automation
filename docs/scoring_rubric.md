# One-Page Scoring Rubric

- Defined Need (need): +1 point (confirms a real automation, AI, or software use case).
- Budget Present (budget): +2 points (filters out non-commercial or free-help inquiries).
- Timeline Present (timeline): +2 points (signals urgency and buying readiness).
- Decision-Maker (decision_maker): +1 point (founder, CTO, or owner speeds up deal flow).
- Contact Present (email/phone): +1 point (enables follow-up or meeting booking).

## Score Tiers & Routing
- Hot (>= 5 points, no missing critical fields): Route to book_consultation_meeting (sales_ae).
- Warm (>= 1 point with defined need): Route to send_personalized_followup (sdr_automation) with up to 2 clarifying questions.
- Cold (0 points, non-buyer, spam, or opt-out): Route to low_touch_nurture_or_park or suppress_and_opt_out.
- Handover Override: Sensitive, legal, refund, abuse, or human requests go straight to human_lead_specialist; low confidence (< 0.60) goes to human_reviewer.