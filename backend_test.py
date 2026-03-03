import requests
import sys
import json
from datetime import datetime

class KnotsBudgetAPITester:
    def __init__(self, base_url="https://budget-coordinator.preview.emergentagent.com"):
        self.base_url = base_url
        self.token = None
        self.user_id = None
        self.tests_run = 0
        self.tests_passed = 0
        self.created_resources = {
            'categories': [],
            'subcategories': [],
            'vendors': [],
            'budget_plans': [],
            'users': []
        }

    def run_test(self, name, method, endpoint, expected_status, data=None, files=None):
        """Run a single API test"""
        url = f"{self.base_url}/api/{endpoint}"
        headers = {'Content-Type': 'application/json'}
        if self.token:
            headers['Authorization'] = f'Bearer {self.token}'

        self.tests_run += 1
        print(f"\n🔍 Testing {name}...")
        print(f"   URL: {url}")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=headers)
            elif method == 'POST':
                if files:
                    # Remove Content-Type for file uploads
                    headers.pop('Content-Type', None)
                    response = requests.post(url, headers=headers, files=files)
                else:
                    response = requests.post(url, json=data, headers=headers)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=headers)
            elif method == 'DELETE':
                response = requests.delete(url, headers=headers)

            print(f"   Status: {response.status_code}")
            success = response.status_code == expected_status
            
            if success:
                self.tests_passed += 1
                print(f"✅ Passed")
                try:
                    response_data = response.json() if response.content else {}
                    return success, response_data
                except:
                    return success, {}
            else:
                print(f"❌ Failed - Expected {expected_status}, got {response.status_code}")
                try:
                    error_data = response.json()
                    print(f"   Error: {error_data}")
                except:
                    print(f"   Response: {response.text}")
                return False, {}

        except Exception as e:
            print(f"❌ Failed - Error: {str(e)}")
            return False, {}

    def test_health_check(self):
        """Test API health check"""
        success, response = self.run_test(
            "Health Check",
            "GET", 
            "health",
            200
        )
        return success

    def test_register(self):
        """Test user registration"""
        register_data = {
            "email": "admin@knots.com",
            "name": "KNOTS Admin",
            "password": "admin123",
            "role": "admin"
        }
        
        success, response = self.run_test(
            "User Registration", 
            "POST", 
            "auth/register", 
            200, 
            data=register_data
        )
        
        if success and 'access_token' in response:
            self.token = response['access_token']
            self.user_id = response['user']['id']
            print(f"   Token obtained: {self.token[:20]}...")
            return True
        return False

    def test_login(self):
        """Test user login"""
        login_data = {
            "email": "admin@knots.com",
            "password": "admin123"
        }
        
        success, response = self.run_test(
            "User Login", 
            "POST", 
            "auth/login", 
            200, 
            data=login_data
        )
        
        if success and 'access_token' in response:
            self.token = response['access_token']
            self.user_id = response['user']['id']
            print(f"   Token obtained: {self.token[:20]}...")
            return True
        return False

    def test_get_current_user(self):
        """Test get current user"""
        success, response = self.run_test(
            "Get Current User",
            "GET",
            "auth/me",
            200
        )
        return success and response.get('email') == 'admin@knots.com'

    def test_categories_crud(self):
        """Test Categories CRUD operations"""
        # Create category
        category_data = {
            "name": "Reception",
            "description": "Reception and party expenses", 
            "default_percentage": 40.0
        }
        
        success, response = self.run_test(
            "Create Category",
            "POST",
            "categories",
            200,
            data=category_data
        )
        
        if not success:
            return False
            
        category_id = response.get('id')
        if category_id:
            self.created_resources['categories'].append(category_id)
        
        # Get all categories
        success, response = self.run_test(
            "Get All Categories",
            "GET",
            "categories",
            200
        )
        
        if not success or not isinstance(response, list):
            return False
        
        # Update category
        update_data = {
            "name": "Reception Updated",
            "description": "Updated reception expenses",
            "default_percentage": 35.0
        }
        
        success, response = self.run_test(
            "Update Category",
            "PUT",
            f"categories/{category_id}",
            200,
            data=update_data
        )
        
        return success

    def test_subcategories_crud(self):
        """Test Sub-Categories CRUD operations"""
        if not self.created_resources['categories']:
            print("❌ No categories available for subcategory test")
            return False
            
        category_id = self.created_resources['categories'][0]
        
        # Create subcategory
        subcategory_data = {
            "name": "Flowers",
            "category_id": category_id,
            "description": "Floral arrangements",
            "default_percentage": 15.0
        }
        
        success, response = self.run_test(
            "Create Sub-Category",
            "POST",
            "subcategories",
            200,
            data=subcategory_data
        )
        
        if not success:
            return False
            
        subcategory_id = response.get('id')
        if subcategory_id:
            self.created_resources['subcategories'].append(subcategory_id)
        
        # Get all subcategories
        success, response = self.run_test(
            "Get All Sub-Categories",
            "GET",
            "subcategories",
            200
        )
        
        if not success or not isinstance(response, list):
            return False
        
        # Update subcategory
        update_data = {
            "name": "Flowers Updated",
            "category_id": category_id,
            "description": "Updated floral arrangements",
            "default_percentage": 12.0
        }
        
        success, response = self.run_test(
            "Update Sub-Category",
            "PUT",
            f"subcategories/{subcategory_id}",
            200,
            data=update_data
        )
        
        return success

    def test_vendors_crud(self):
        """Test Vendors CRUD operations"""
        if not self.created_resources['subcategories']:
            print("❌ No subcategories available for vendor test")
            return False
            
        subcategory_id = self.created_resources['subcategories'][0]
        
        # Create vendor
        vendor_data = {
            "name": "Elegant Florals",
            "sub_category_id": subcategory_id,
            "contact": "+1-555-0123",
            "email": "info@elegantflorals.com",
            "price_tier": "Mid",
            "min_price": 1000,
            "max_price": 5000,
            "notes": "Premium floral arrangements"
        }
        
        success, response = self.run_test(
            "Create Vendor",
            "POST",
            "vendors",
            200,
            data=vendor_data
        )
        
        if not success:
            return False
            
        vendor_id = response.get('id')
        if vendor_id:
            self.created_resources['vendors'].append(vendor_id)
        
        # Get all vendors
        success, response = self.run_test(
            "Get All Vendors",
            "GET",
            "vendors",
            200
        )
        
        if not success or not isinstance(response, list):
            return False
        
        # Update vendor
        update_data = {
            "name": "Elegant Florals Updated",
            "sub_category_id": subcategory_id,
            "contact": "+1-555-0124",
            "email": "updated@elegantflorals.com",
            "price_tier": "Premium",
            "min_price": 1500,
            "max_price": 7000,
            "notes": "Updated premium floral arrangements"
        }
        
        success, response = self.run_test(
            "Update Vendor",
            "PUT",
            f"vendors/{vendor_id}",
            200,
            data=update_data
        )
        
        return success

    def test_budget_plans_crud(self):
        """Test Budget Plans CRUD operations"""
        if not self.created_resources['subcategories']:
            print("❌ No subcategories available for budget plan test")
            return False
            
        subcategory_id = self.created_resources['subcategories'][0]
        
        # Create budget plan
        budget_data = {
            "name": "Smith Wedding 2024",
            "client_name": "John & Jane Smith",
            "client_email": "smiths@example.com",
            "total_budget": 50000,
            "notes": "Beautiful outdoor wedding",
            "allocations": [
                {
                    "sub_category_id": subcategory_id,
                    "percentage": 15.0,
                    "amount": 7500
                }
            ]
        }
        
        success, response = self.run_test(
            "Create Budget Plan",
            "POST",
            "budget-plans",
            200,
            data=budget_data
        )
        
        if not success:
            return False
            
        budget_id = response.get('id')
        if budget_id:
            self.created_resources['budget_plans'].append(budget_id)
        
        # Get all budget plans
        success, response = self.run_test(
            "Get All Budget Plans",
            "GET",
            "budget-plans",
            200
        )
        
        if not success or not isinstance(response, list):
            return False
        
        # Get single budget plan
        success, response = self.run_test(
            "Get Single Budget Plan",
            "GET",
            f"budget-plans/{budget_id}",
            200
        )
        
        if not success:
            return False
        
        # Update budget plan
        update_data = {
            "name": "Smith Wedding 2024 Updated",
            "client_name": "John & Jane Smith",
            "client_email": "smiths.updated@example.com",
            "total_budget": 60000,
            "notes": "Updated beautiful outdoor wedding",
            "allocations": [
                {
                    "sub_category_id": subcategory_id,
                    "percentage": 20.0,
                    "amount": 12000
                }
            ]
        }
        
        success, response = self.run_test(
            "Update Budget Plan",
            "PUT",
            f"budget-plans/{budget_id}",
            200,
            data=update_data
        )
        
        return success

    def test_vendor_matching(self):
        """Test vendor matching functionality"""
        if not self.created_resources['subcategories']:
            print("❌ No subcategories available for vendor matching test")
            return False
            
        subcategory_id = self.created_resources['subcategories'][0]
        
        allocation_data = [
            {
                "sub_category_id": subcategory_id,
                "percentage": 15.0,
                "amount": 7500
            }
        ]
        
        success, response = self.run_test(
            "Vendor Matching",
            "POST",
            "vendor-match",
            200,
            data=allocation_data
        )
        
        return success and isinstance(response, list)

    def test_pdf_download(self):
        """Test PDF download functionality"""
        if not self.created_resources['budget_plans']:
            print("❌ No budget plans available for PDF test")
            return False
            
        budget_id = self.created_resources['budget_plans'][0]
        
        # Test PDF download endpoint
        url = f"{self.base_url}/api/budget-plans/{budget_id}/pdf"
        headers = {'Authorization': f'Bearer {self.token}'}
        
        self.tests_run += 1
        print(f"\n🔍 Testing PDF Download...")
        print(f"   URL: {url}")
        
        try:
            response = requests.get(url, headers=headers)
            print(f"   Status: {response.status_code}")
            
            if response.status_code == 200:
                content_type = response.headers.get('content-type', '')
                if 'application/pdf' in content_type:
                    self.tests_passed += 1
                    print("✅ Passed - PDF downloaded successfully")
                    return True
                else:
                    print(f"❌ Failed - Wrong content type: {content_type}")
            else:
                print(f"❌ Failed - Status {response.status_code}")
            
        except Exception as e:
            print(f"❌ Failed - Error: {str(e)}")
        
        return False

    def test_user_management(self):
        """Test user management (if current user has permissions)"""
        # Get all users
        success, response = self.run_test(
            "Get All Users",
            "GET",
            "users",
            200
        )
        
        if not success:
            return False
        
        # Create new user
        user_data = {
            "email": "testuser@knots.com",
            "name": "Test User",
            "password": "testpass123",
            "role": "admin"
        }
        
        success, response = self.run_test(
            "Create User",
            "POST",
            "users",
            200,
            data=user_data
        )
        
        if success and response.get('id'):
            self.created_resources['users'].append(response['id'])
        
        return success

    def cleanup_resources(self):
        """Clean up created test resources"""
        print(f"\n🧹 Cleaning up test resources...")
        
        # Delete budget plans
        for budget_id in self.created_resources['budget_plans']:
            self.run_test("Delete Budget Plan", "DELETE", f"budget-plans/{budget_id}", 200)
        
        # Delete vendors
        for vendor_id in self.created_resources['vendors']:
            self.run_test("Delete Vendor", "DELETE", f"vendors/{vendor_id}", 200)
        
        # Delete subcategories
        for subcategory_id in self.created_resources['subcategories']:
            self.run_test("Delete Sub-Category", "DELETE", f"subcategories/{subcategory_id}", 200)
        
        # Delete categories
        for category_id in self.created_resources['categories']:
            self.run_test("Delete Category", "DELETE", f"categories/{category_id}", 200)
        
        # Delete users (except current user)
        for user_id in self.created_resources['users']:
            if user_id != self.user_id:  # Don't delete self
                self.run_test("Delete User", "DELETE", f"users/{user_id}", 200)

    def run_all_tests(self):
        """Run all API tests"""
        print("🚀 Starting KNOTS Wedding Budget Planner API Tests")
        print(f"Backend URL: {self.base_url}")
        print("=" * 60)
        
        # Test authentication first
        if not self.test_health_check():
            print("❌ Health check failed, stopping tests")
            return False
            
        # Try to login first, register if login fails
        if not self.test_login():
            if not self.test_register():
                print("❌ Authentication failed, stopping tests")
                return False
        
        if not self.test_get_current_user():
            print("❌ Current user check failed")
            return False
        
        # Test CRUD operations
        if not self.test_categories_crud():
            print("❌ Categories CRUD failed")
            return False
            
        if not self.test_subcategories_crud():
            print("❌ Sub-Categories CRUD failed")
            return False
            
        if not self.test_vendors_crud():
            print("❌ Vendors CRUD failed")
            return False
            
        if not self.test_budget_plans_crud():
            print("❌ Budget Plans CRUD failed")
            return False
        
        # Test additional features
        if not self.test_vendor_matching():
            print("❌ Vendor matching failed")
            
        if not self.test_pdf_download():
            print("❌ PDF download failed")
        
        if not self.test_user_management():
            print("❌ User management failed")
        
        # Cleanup
        self.cleanup_resources()
        
        # Print results
        print(f"\n📊 Test Results:")
        print(f"   Tests Run: {self.tests_run}")
        print(f"   Tests Passed: {self.tests_passed}")
        print(f"   Success Rate: {(self.tests_passed / self.tests_run * 100):.1f}%")
        
        success_rate = (self.tests_passed / self.tests_run) if self.tests_run > 0 else 0
        return success_rate >= 0.8  # 80% success rate threshold

def main():
    tester = KnotsBudgetAPITester()
    success = tester.run_all_tests()
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())