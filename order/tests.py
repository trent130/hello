from django.test import TestCase


class RetiredOrderEndpointsTest(TestCase):
    def test_nested_order_paths_return_gone_with_sunset_header(self):
        response = self.client.get("/order/order")

        self.assertEqual(response.status_code, 410)
        self.assertIn("Sunset", response.headers)
        self.assertIn("detail", response.json())

    def test_bare_order_prefix_is_gone_for_get_and_post(self):
        for method in (self.client.get, self.client.post):
            response = method("/order")

            self.assertEqual(response.status_code, 410)
            self.assertIn("Sunset", response.headers)
