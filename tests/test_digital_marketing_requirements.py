import unittest

from app.agents.domain_requirements import requirement_areas_for_intents


class DigitalMarketingRequirementsTests(unittest.TestCase):
    def test_strategy_gets_strategic_requirements(self):
        areas = requirement_areas_for_intents(
            "digital_marketing",
            ["strategy"],
        )

        self.assertIn("marketing_objective", areas)
        self.assertIn("target_audience", areas)
        self.assertIn("positioning", areas)
        self.assertIn("offer", areas)
        self.assertIn("kpis_measurement", areas)
        self.assertNotIn("paid_advertising", areas)

    def test_seo_gets_search_and_measurement_requirements(self):
        areas = requirement_areas_for_intents(
            "digital_marketing",
            ["seo"],
        )

        self.assertIn("marketing_objective", areas)
        self.assertIn("target_audience", areas)
        self.assertIn("content_strategy", areas)
        self.assertIn("tracking_attribution", areas)
        self.assertIn("kpis_measurement", areas)
        self.assertNotIn("paid_advertising", areas)

    def test_paid_advertising_gets_campaign_requirements(self):
        areas = requirement_areas_for_intents(
            "digital_marketing",
            ["paid_advertising"],
        )

        self.assertIn("paid_advertising", areas)
        self.assertIn("campaign_plan", areas)
        self.assertIn("budget_resources", areas)
        self.assertIn("tracking_attribution", areas)
        self.assertIn("compliance_risk", areas)

    def test_lead_generation_gets_lead_and_funnel_requirements(self):
        areas = requirement_areas_for_intents(
            "digital_marketing",
            ["lead_generation"],
        )

        self.assertIn("lead_generation", areas)
        self.assertIn("funnel", areas)
        self.assertIn("customer_journey", areas)
        self.assertIn("tracking_attribution", areas)
        self.assertIn("kpis_measurement", areas)

    def test_conversion_optimization_gets_conversion_requirements(self):
        areas = requirement_areas_for_intents(
            "digital_marketing",
            ["conversion_optimization"],
        )

        self.assertIn("conversion_optimization", areas)
        self.assertIn("funnel", areas)
        self.assertIn("analytics_insights", areas)
        self.assertIn("experimentation_optimization", areas)

    def test_marketing_analytics_gets_measurement_requirements(self):
        areas = requirement_areas_for_intents(
            "digital_marketing",
            ["marketing_analytics"],
        )

        self.assertIn("tracking_attribution", areas)
        self.assertIn("kpis_measurement", areas)
        self.assertIn("analytics_insights", areas)
        self.assertIn("experimentation_optimization", areas)
        self.assertNotIn("paid_advertising", areas)

    def test_multiple_marketing_intents_combine_requirements(self):
        areas = requirement_areas_for_intents(
            "digital_marketing",
            [
                "paid_advertising",
                "lead_generation",
                "conversion_optimization",
            ],
        )

        self.assertIn("paid_advertising", areas)
        self.assertIn("lead_generation", areas)
        self.assertIn("conversion_optimization", areas)
        self.assertIn("funnel", areas)
        self.assertIn("campaign_plan", areas)
        self.assertIn("tracking_attribution", areas)


if __name__ == "__main__":
    unittest.main()
