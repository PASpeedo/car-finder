import unittest
from collector.rules import classify, assess_comparables

def listing(title,url="https://sfbay.craigslist.org/sfc/cto/d/san-francisco-classic-car/7890123456.html"):
    return {"title":title,"url":url,"description":"","source":"craigslist-email"}

class RulesTests(unittest.TestCase):
    def test_owner_is_unverified(self):
        a=classify(listing("1984 Porsche 911 - $19,000"))
        self.assertEqual(a["seller_type"],"owner_category")
        self.assertEqual(a["status"],"review")
        self.assertLess(a["score"],90)
    def test_dealer_path_excluded(self):
        a=classify(listing("1984 Porsche 911 $15,000","https://sfbay.craigslist.org/sfc/ctd/d/x/7890123456.html"))
        self.assertEqual(a["status"],"excluded_dealer")
    def test_disguised_dealer(self):
        a=classify(listing("Porsche 911 1984 $19,000 dealer fees apply"))
        self.assertEqual(a["status"],"excluded_dealer")
    def test_out_of_budget(self):
        self.assertEqual(classify(listing("1984 Porsche 911 $36,000"))["status"],"excluded_price")
    def test_later_model(self):
        self.assertEqual(classify(listing("1999 Porsche 911 $12,000"))["status"],"excluded_year")
    def test_parts(self):
        self.assertEqual(classify(listing("Porsche 911 engine only $4000"))["status"],"excluded_parts")
    def test_overlooked_911(self):
        a=classify(listing("1982 911 SC Targa $18,000"))
        self.assertEqual(a["status"],"review")
        self.assertIn("Porsche make inferred; verify photos",a["flags"])
    def test_ambiguous_911_goes_to_review_queue(self):
        a=classify(listing("911 bargain $12000"))
        self.assertEqual(a["status"],"verify_model")
    def test_no_comps_no_market_claim(self):
        r=assess_comparables({"title":"1984 Porsche 911 Coupe","year":1984,"price":18000},[])
        self.assertEqual(r["status"],"insufficient_data")
        self.assertIsNone(r["discount_pct"])
    def test_three_verified_comps_only(self):
        comps=[{"year":1983,"body":"coupe","condition":"driver","sold_price":50000,"verified_sold":True,"source_url":"https://example.org/a"},
               {"year":1984,"body":"coupe","condition":"driver","sold_price":55000,"verified_sold":True,"source_url":"https://example.org/b"},
               {"year":1985,"body":"coupe","condition":"driver","sold_price":60000,"verified_sold":True,"source_url":"https://example.org/c"},
               {"year":1984,"body":"coupe","condition":"driver","sold_price":100000,"verified_sold":False,"source_url":"https://example.org/d"}]
        r=assess_comparables({"title":"1984 Porsche 911 Coupe","year":1984,"price":18000},comps)
        self.assertEqual(r["median_sold_price"],55000)
        self.assertEqual(r["comps"],3)
        self.assertEqual(r["discount_pct"],67.3)

if __name__=="__main__":unittest.main()


class CleanupTests(unittest.TestCase):
    def test_wanted_ads_excluded(self):
        from rules import classify
        self.assertEqual(classify({"title":"Want to buy non running Porsche 911","url":"https://www.craigslist.org/view/d/tucson-want-to-buy-non-running-porsche/5CCZ8P2kHZcTho99JhBFjw"})["status"],"excluded_wanted_ad")
        self.assertEqual(classify({"title":"Porsche carrera","url":"https://www.craigslist.org/view/d/tacoma-wanted-porsche-911/xkcuSVgBDfMUvoHcF2ZHHg"})["status"],"excluded_wanted_ad")
    def test_914_targa_excluded(self):
        from rules import classify
        self.assertEqual(classify({"title":"1973 Porsche 914 2.0 Litre, 5 Speed Targa","url":"https://www.craigslist.org/view/d/ogden-1973-porsche-litre-speed-targa/kz58hEVxXuZfx4RGacFzJw"})["status"],"excluded_other_model")
    def test_real_911_kept(self):
        from rules import classify
        self.assertEqual(classify({"title":"1977 Porsche 911S Targa Classic","url":"https://www.craigslist.org/view/d/seattle-1977-porsche-911s-targa-classic/f7G2mCcgT5qVsv5khyEJJx"})["status"],"review")
    def test_same_car_different_codes_same_key(self):
        from rules import listing_key
        a=listing_key("https://www.craigslist.org/view/d/seattle-1977-porsche-911s-targa-classic/f7G2mCcgT5qVsv5khyEJJx")
        b=listing_key("https://www.craigslist.org/view/d/seattle-1977-porsche-911s-targa-classic/kDUQXVMTjuRcRStiu4jnij")
        self.assertEqual(a,b)


class NotPorscheTests(unittest.TestCase):
    def test_jeep_excluded(self):
        from rules import classify
        self.assertEqual(classify({"title":"1993 JEEP WRANGLER SE 4X4","url":"https://www.craigslist.org/view/d/el-cajon-1993-jeep-wrangler-se-4x4-yj/3tdaXcKGTrVhd5e4U2FZ9u"})["status"],"excluded_not_porsche")
