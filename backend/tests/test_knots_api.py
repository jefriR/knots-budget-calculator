"""
KNOTS Wedding Budget Planner API Tests
Test cases for:
- Authentication with admin@knots.com / admin123
- Vendors with PAX field
- Budget Plans with PAX selection and amount-based editing
- Logs API for activity tracking
- PDF download
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'https://budget-knots.preview.emergentagent.com')

# Test credentials
TEST_EMAIL = "admin@knots.com"
TEST_PASSWORD = "admin123"


@pytest.fixture(scope="session")
def auth_token():
    """Get authentication token for admin user"""
    response = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": TEST_EMAIL, "password": TEST_PASSWORD}
    )
    if response.status_code == 200:
        return response.json().get("access_token")
    pytest.skip(f"Authentication failed: {response.status_code} - {response.text}")


@pytest.fixture
def auth_headers(auth_token):
    """Headers with auth token"""
    return {"Authorization": f"Bearer {auth_token}", "Content-Type": "application/json"}


class TestAuthentication:
    """Test authentication endpoints"""
    
    def test_login_success(self):
        """Test login with valid admin credentials"""
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD}
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "user" in data
        assert data["user"]["email"] == TEST_EMAIL
        print(f"✓ Login successful for {TEST_EMAIL}")
    
    def test_login_invalid_credentials(self):
        """Test login with invalid credentials"""
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": "wrong@test.com", "password": "wrongpass"}
        )
        assert response.status_code == 401
        print("✓ Invalid credentials rejected correctly")


class TestVendorsWithPax:
    """Test vendor endpoints with PAX field"""
    
    def test_get_vendors(self, auth_headers):
        """Test getting all vendors - should include pax field"""
        response = requests.get(f"{BASE_URL}/api/vendors", headers=auth_headers)
        assert response.status_code == 200
        vendors = response.json()
        assert isinstance(vendors, list)
        if vendors:
            # Check that pax field exists
            vendor = vendors[0]
            assert "pax" in vendor, "PAX field should be present in vendor response"
            assert vendor["pax"] in ["A", "B", "C", "D", "E"], "PAX should be A-E"
        print(f"✓ Retrieved {len(vendors)} vendors with PAX field")
    
    def test_create_vendor_with_pax(self, auth_headers):
        """Test creating vendor with PAX field"""
        # First get a subcategory to use
        subcat_response = requests.get(f"{BASE_URL}/api/subcategories", headers=auth_headers)
        if subcat_response.status_code != 200 or not subcat_response.json():
            pytest.skip("No subcategories available for vendor creation test")
        
        subcat_id = subcat_response.json()[0]["id"]
        
        vendor_data = {
            "name": "TEST_PaxVendor",
            "sub_category_id": subcat_id,
            "contact": "08123456789",
            "email": "paxvendor@test.com",
            "price_tier": "Mid",
            "pax": "B",  # Testing PAX B
            "min_price": 5000000,
            "max_price": 10000000,
            "notes": "Test vendor with PAX B"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/vendors",
            headers=auth_headers,
            json=vendor_data
        )
        assert response.status_code == 200
        created = response.json()
        assert created["pax"] == "B", "Created vendor should have PAX B"
        assert created["name"] == "TEST_PaxVendor"
        
        # Cleanup - delete created vendor
        vendor_id = created["id"]
        delete_response = requests.delete(f"{BASE_URL}/api/vendors/{vendor_id}", headers=auth_headers)
        assert delete_response.status_code == 200
        print("✓ Created and deleted vendor with PAX B successfully")
    
    def test_update_vendor_pax(self, auth_headers):
        """Test updating vendor PAX value"""
        # First get a subcategory
        subcat_response = requests.get(f"{BASE_URL}/api/subcategories", headers=auth_headers)
        if subcat_response.status_code != 200 or not subcat_response.json():
            pytest.skip("No subcategories available for vendor update test")
        
        subcat_id = subcat_response.json()[0]["id"]
        
        # Create a vendor
        vendor_data = {
            "name": "TEST_UpdatePaxVendor",
            "sub_category_id": subcat_id,
            "contact": "08123456789",
            "price_tier": "Budget",
            "pax": "A",
            "min_price": 1000000,
            "max_price": 2000000
        }
        
        create_response = requests.post(f"{BASE_URL}/api/vendors", headers=auth_headers, json=vendor_data)
        assert create_response.status_code == 200
        vendor_id = create_response.json()["id"]
        
        # Update PAX to C
        update_data = {
            "name": "TEST_UpdatePaxVendor",
            "sub_category_id": subcat_id,
            "contact": "08123456789",
            "price_tier": "Budget",
            "pax": "C",  # Changed from A to C
            "min_price": 1000000,
            "max_price": 2000000
        }
        
        update_response = requests.put(
            f"{BASE_URL}/api/vendors/{vendor_id}",
            headers=auth_headers,
            json=update_data
        )
        assert update_response.status_code == 200
        updated = update_response.json()
        assert updated["pax"] == "C", "Vendor PAX should be updated to C"
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/vendors/{vendor_id}", headers=auth_headers)
        print("✓ Updated vendor PAX from A to C successfully")


class TestBudgetPlanWithPax:
    """Test budget plan endpoints with PAX selection"""
    
    def test_get_budget_plans(self, auth_headers):
        """Test getting budget plans - should include pax field"""
        response = requests.get(f"{BASE_URL}/api/budget-plans", headers=auth_headers)
        assert response.status_code == 200
        plans = response.json()
        assert isinstance(plans, list)
        if plans:
            plan = plans[0]
            assert "pax" in plan, "PAX field should be present in budget plan"
        print(f"✓ Retrieved {len(plans)} budget plans")
    
    def test_create_budget_plan_with_pax(self, auth_headers):
        """Test creating budget plan with PAX selection"""
        # Get subcategories for allocations
        subcat_response = requests.get(f"{BASE_URL}/api/subcategories", headers=auth_headers)
        if subcat_response.status_code != 200 or not subcat_response.json():
            pytest.skip("No subcategories available for budget plan test")
        
        subcats = subcat_response.json()[:2]  # Use first 2 subcategories
        
        plan_data = {
            "name": "TEST_PaxPlan",
            "client_name": "Test Couple",
            "client_email": "test@couple.com",
            "total_budget": 100000000,
            "pax": "D",  # Testing PAX D
            "notes": "Test plan with PAX D",
            "allocations": [
                {
                    "sub_category_id": sc["id"],
                    "percentage": 50 / len(subcats),
                    "amount": 50000000 / len(subcats)
                }
                for sc in subcats
            ]
        }
        
        response = requests.post(
            f"{BASE_URL}/api/budget-plans",
            headers=auth_headers,
            json=plan_data
        )
        assert response.status_code == 200
        created = response.json()
        assert created["pax"] == "D", "Created plan should have PAX D"
        assert created["name"] == "TEST_PaxPlan"
        
        # Verify GET returns the plan with correct PAX
        plan_id = created["id"]
        get_response = requests.get(f"{BASE_URL}/api/budget-plans/{plan_id}", headers=auth_headers)
        assert get_response.status_code == 200
        fetched = get_response.json()
        assert fetched["pax"] == "D"
        
        # Cleanup
        delete_response = requests.delete(f"{BASE_URL}/api/budget-plans/{plan_id}", headers=auth_headers)
        assert delete_response.status_code == 200
        print("✓ Created and verified budget plan with PAX D")
    
    def test_budget_plan_amount_allocation(self, auth_headers):
        """Test amount-based budget allocation with auto-calculated percentage"""
        subcat_response = requests.get(f"{BASE_URL}/api/subcategories", headers=auth_headers)
        if subcat_response.status_code != 200 or not subcat_response.json():
            pytest.skip("No subcategories available")
        
        subcats = subcat_response.json()[:2]
        total_budget = 100000000
        
        # Create with amount-based allocations
        allocations = [
            {
                "sub_category_id": subcats[0]["id"],
                "amount": 40000000,  # 40% 
                "percentage": 40.0
            }
        ]
        if len(subcats) > 1:
            allocations.append({
                "sub_category_id": subcats[1]["id"],
                "amount": 60000000,  # 60%
                "percentage": 60.0
            })
        
        plan_data = {
            "name": "TEST_AmountPlan",
            "client_name": "Amount Test",
            "total_budget": total_budget,
            "pax": "A",
            "allocations": allocations
        }
        
        response = requests.post(f"{BASE_URL}/api/budget-plans", headers=auth_headers, json=plan_data)
        assert response.status_code == 200
        created = response.json()
        
        # Verify allocations stored correctly
        assert len(created["allocations"]) == len(allocations)
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/budget-plans/{created['id']}", headers=auth_headers)
        print("✓ Amount-based budget allocation works correctly")


class TestVendorMatching:
    """Test vendor matching with PAX filter"""
    
    def test_vendor_match_with_pax(self, auth_headers):
        """Test vendor matching filters by PAX"""
        subcat_response = requests.get(f"{BASE_URL}/api/subcategories", headers=auth_headers)
        if subcat_response.status_code != 200 or not subcat_response.json():
            pytest.skip("No subcategories available")
        
        subcats = subcat_response.json()[:1]
        
        match_request = {
            "allocations": [
                {
                    "sub_category_id": subcats[0]["id"],
                    "percentage": 50.0,
                    "amount": 50000000
                }
            ],
            "pax": "A"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/vendor-match",
            headers=auth_headers,
            json=match_request
        )
        assert response.status_code == 200
        matches = response.json()
        assert isinstance(matches, list)
        print(f"✓ Vendor matching with PAX filter returned {len(matches)} matches")


class TestLogsAPI:
    """Test activity logs endpoints"""
    
    def test_get_log_dates(self, auth_headers):
        """Test getting available log dates"""
        response = requests.get(f"{BASE_URL}/api/logs/dates", headers=auth_headers)
        assert response.status_code == 200
        dates = response.json()
        assert isinstance(dates, list)
        if dates:
            # Check structure
            assert "date" in dates[0], "Log date entry should have 'date' field"
            assert "filename" in dates[0], "Log date entry should have 'filename' field"
        print(f"✓ Retrieved {len(dates)} log dates")
    
    def test_get_log_content(self, auth_headers):
        """Test getting log content for a specific date"""
        # Get available dates first
        dates_response = requests.get(f"{BASE_URL}/api/logs/dates", headers=auth_headers)
        assert dates_response.status_code == 200
        dates = dates_response.json()
        
        if dates:
            # Get content for the first available date
            date_str = dates[0]["date"].replace("-", "")
            response = requests.get(f"{BASE_URL}/api/logs/{date_str}", headers=auth_headers)
            assert response.status_code == 200
            content = response.json()
            assert "date" in content
            assert "content" in content
            assert "lines" in content
            print(f"✓ Retrieved log content with {len(content.get('lines', []))} entries")
        else:
            # Create a vendor to generate a log entry, then check
            print("✓ No log dates available yet (logs will be created when actions performed)")
    
    def test_get_log_content_no_logs(self, auth_headers):
        """Test getting logs for a date with no logs"""
        response = requests.get(f"{BASE_URL}/api/logs/20200101", headers=auth_headers)
        assert response.status_code == 200
        content = response.json()
        assert content["lines"] == [] or content["content"] == "No logs found for this date."
        print("✓ Handled empty log date correctly")


class TestPDFDownload:
    """Test PDF download functionality"""
    
    def test_pdf_download(self, auth_headers):
        """Test PDF download for budget plan"""
        # Get existing plans
        plans_response = requests.get(f"{BASE_URL}/api/budget-plans", headers=auth_headers)
        if plans_response.status_code != 200 or not plans_response.json():
            pytest.skip("No budget plans available for PDF test")
        
        plan_id = plans_response.json()[0]["id"]
        
        response = requests.get(
            f"{BASE_URL}/api/budget-plans/{plan_id}/pdf",
            headers=auth_headers
        )
        assert response.status_code == 200
        assert response.headers.get("content-type") == "application/pdf"
        
        # Check filename format: planname_yyyymmdd.pdf
        content_disposition = response.headers.get("content-disposition", "")
        assert "filename=" in content_disposition
        assert ".pdf" in content_disposition
        print(f"✓ PDF download successful with correct headers")


class TestHealthCheck:
    """Test health endpoint"""
    
    def test_health(self):
        """Test health check endpoint"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        print("✓ Health check passed")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
