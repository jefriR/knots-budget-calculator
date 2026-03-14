-- KNOTS Wedding Budget Planner - MySQL Database Schema
-- Run these queries to create the required tables

-- Create Database
CREATE DATABASE IF NOT EXISTS knots_wedding CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE knots_wedding;

-- Users Table
CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(36) PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    password VARCHAR(255) NOT NULL,
    role VARCHAR(50) DEFAULT 'admin',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Categories Table
CREATE TABLE IF NOT EXISTS categories (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    description TEXT DEFAULT '',
    default_percentage FLOAT DEFAULT 20.0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_categories_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Sub-Categories Table
CREATE TABLE IF NOT EXISTS subcategories (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    category_id VARCHAR(36) NOT NULL,
    description TEXT DEFAULT '',
    default_percentage FLOAT DEFAULT 10.0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE,
    INDEX idx_subcategories_category (category_id),
    INDEX idx_subcategories_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Vendors Table
CREATE TABLE IF NOT EXISTS vendors (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    sub_category_id VARCHAR(36) NOT NULL,
    contact VARCHAR(255) NOT NULL,
    email VARCHAR(255) DEFAULT '',
    price_tier VARCHAR(50) NOT NULL COMMENT 'Budget, Mid, Premium',
    pax VARCHAR(10) DEFAULT 'A' COMMENT 'A=100-200, B=200-400, C=400-500, D=500-1000, E=1000+',
    min_price FLOAT DEFAULT 0,
    max_price FLOAT DEFAULT 0,
    notes TEXT DEFAULT '',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (sub_category_id) REFERENCES subcategories(id) ON DELETE CASCADE,
    INDEX idx_vendors_subcategory (sub_category_id),
    INDEX idx_vendors_price_tier (price_tier),
    INDEX idx_vendors_pax (pax),
    INDEX idx_vendors_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Budget Plans Table
CREATE TABLE IF NOT EXISTS budget_plans (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    client_name VARCHAR(255) NOT NULL,
    client_email VARCHAR(255) DEFAULT '',
    total_budget FLOAT NOT NULL,
    pax VARCHAR(10) DEFAULT 'A' COMMENT 'A=100-200, B=200-400, C=400-500, D=500-1000, E=1000+',
    allocations JSON DEFAULT NULL COMMENT 'JSON array of budget allocations',
    vendor_matches JSON DEFAULT NULL COMMENT 'JSON array of vendor matches',
    notes TEXT DEFAULT '',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_budget_plans_client (client_name),
    INDEX idx_budget_plans_pax (pax),
    INDEX idx_budget_plans_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Insert default admin user (password: admin123)
-- Password hash: $2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4qL5OQQMwvJ5zKXe
INSERT INTO users (id, email, name, password, role) VALUES 
(UUID(), 'admin@knots.com', 'Admin User', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/X4qL5OQQMwvJ5zKXe', 'admin')
ON DUPLICATE KEY UPDATE name = name;

-- Sample Categories
INSERT INTO categories (id, name, description, default_percentage) VALUES
(UUID(), 'Groom', 'Expenses related to the groom', 10.0),
(UUID(), 'Bride', 'Expenses related to the bride', 15.0),
(UUID(), 'Family', 'Family related expenses', 15.0),
(UUID(), 'Holy Ceremony', 'Religious ceremony expenses', 20.0),
(UUID(), 'Reception', 'Reception and party expenses', 40.0)
ON DUPLICATE KEY UPDATE name = name;
