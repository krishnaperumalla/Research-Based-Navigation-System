"""
Semantic Scholar Paper Pathfinder - Dynamic Content Version
Properly waits for JavaScript-rendered content
"""

import time
import os
import heapq
import json
from datetime import datetime
from sentence_transformers import SentenceTransformer, util

# Selenium imports
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutExceptions

# =============================================================================
# CONFIGURATION
# =============================================================================
MODEL_PATH = "./my_bert_model"
STORAGE_FILE = "./paper_path.jsonl"
SEMANTICSCHOLAR_BASE = "https://www.semanticscholar.org"

# =============================================================================
# INITIALIZATION
# =============================================================================
print("=" * 70)
print("  📚 SEMANTIC SCHOLAR PAPER PATHFINDER")
print("=" * 70)

print("\n[1/2] Loading AI Model...")
if os.path.exists(MODEL_PATH):
    model = SentenceTransformer(MODEL_PATH)
    print("      ✓ Model loaded successfully")
else:
    print(f"      ✗ Error: Model not found at {MODEL_PATH}")
    print("      → Please run download_model.py first")
    exit(1)

print("\n[2/2] Initializing Browser...")
chrome_options = Options()
# chrome_options.add_argument("--headless")
chrome_options.add_argument("--disable-blink-features=AutomationControlled")
chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
chrome_options.add_experimental_option('useAutomationExtension', False)
driver = webdriver.Chrome(
    service=Service(ChromeDriverManager().install()), 
    options=chrome_options
)
driver.maximize_window()
print("      ✓ Browser ready")

# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

# Global flag to track if CAPTCHA has been handled
captcha_handled = False

def wait_for_captcha_if_needed():
    """Check if CAPTCHA is present and wait for user to complete it - only once"""
    global captcha_handled
    
    if captcha_handled:
        return False
    
    try:
        page_source = driver.page_source.lower()
        if 'captcha' in page_source or 'verification' in page_source or 'cloudflare' in page_source or 'challenge' in page_source:
            print("\n" + "!" * 70)
            print("🔐 CAPTCHA/VERIFICATION DETECTED!")
            print("!" * 70)
            print("\n📋 Instructions:")
            print("   1. Look at the browser window")
            print("   2. Complete any verification/CAPTCHA")
            print("   3. Wait until you see search results")
            print("   4. Then press Enter here")
            print("\n" + "!" * 70)
            input("\n✓ Press Enter after verification is complete...")
            time.sleep(3)
            print("   ✓ Continuing...\n")
            captcha_handled = True
            return True
    except:
        pass
    return False


def save_to_file(paper, query=""):
    """Save paper to file"""
    try:
        paper_copy = paper.copy()
        if query:
            paper_copy['search_query'] = query
        
        with open(STORAGE_FILE, 'a', encoding='utf-8') as f:
            f.write(json.dumps(paper_copy, ensure_ascii=False) + '\n')
    except:
        pass


def smart_wait_for_results():
    """Wait intelligently for search results to appear"""
    print("   ⏳ Waiting for results to load...")
    
    max_wait = 15
    start_time = time.time()
    
    while time.time() - start_time < max_wait:
        try:
            # Check if we have any paper-like elements
            page_source = driver.page_source
            
            # Check for common indicators
            if 'search-result' in page_source or 'cl-paper' in page_source or 'paper-row' in page_source:
                print("   ✓ Results detected")
                time.sleep(2)  # Let them fully render
                return True
            
            # Check if CAPTCHA appeared
            if 'captcha' in page_source.lower() or 'verification' in page_source.lower():
                wait_for_captcha_if_needed()
                continue
            
            time.sleep(1)
        except:
            time.sleep(1)
    
    print("   ⚠️  Timeout waiting for results")
    return False


# =============================================================================
# WEB SCRAPING FUNCTIONS
# =============================================================================

def search_paper_web(query):
    """Search for a paper - with better waiting"""
    print(f"\n🔍 Searching: '{query}'")
    
    try:
        # Navigate to search page
        search_url = f"{SEMANTICSCHOLAR_BASE}/search?q={query.replace(' ', '+')}&sort=relevance"
        driver.get(search_url)
        
        # Highlight the search area
        try:
            driver.execute_script("""
                document.body.style.backgroundColor = '#ffff99';
            """)
        except:
            pass
        
        # Wait for results
        if not smart_wait_for_results():
            # Manual intervention
            print("\n   ⏸️  Results may be loading slowly...")
            print("   📱 Check the browser - do you see search results?")
            response = input("   Type 'yes' if you see results, or 'wait' to wait longer: ").strip().lower()
            
            if response == 'wait':
                print("   ⏳ Waiting 10 more seconds...")
                time.sleep(10)
            elif response != 'yes':
                return None
        
        # Now try to extract results
        print("   🔍 Extracting paper information...")
        
        # Method 1: Look for any link with /paper/ in it
        all_links = driver.find_elements(By.TAG_NAME, "a")
        paper_candidates = []
        
        for link in all_links:
            try:
                href = link.get_attribute('href')
                if not href or '/paper/' not in href:
                    continue
                
                text = link.text.strip()
                if len(text) < 10 or len(text) > 300:  # Reasonable title length
                    continue
                
                # Skip navigation links
                if any(skip in text.lower() for skip in ['sign in', 'sign up', 'about', 'blog', 'api', 'search']):
                    continue
                
                paper_candidates.append((text, href))
            except:
                continue
        
        if paper_candidates:
            # Use the first reasonable candidate
            title, url = paper_candidates[0]
            
            # Highlight the selected paper
            try:
                # Find the link element and highlight it
                links = driver.find_elements(By.TAG_NAME, "a")
                for link in links:
                    try:
                        if link.get_attribute('href') == url:
                            driver.execute_script("""
                                arguments[0].style.backgroundColor = '#ffff00';
                                arguments[0].style.padding = '5px';
                                arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});
                            """, link)
                            time.sleep(1)  # Give time to see the highlight
                            break
                    except:
                        continue
            except:
                pass
            
            print(f"   ✓ Found: {title[:60]}...")
            
            # Try to get more info from the page
            year = ""
            citations = 0
            
            try:
                page_text = driver.find_element(By.TAG_NAME, "body").text
                import re
                
                # Look for year near the title
                year_pattern = r'\b(19|20)\d{2}\b'
                years = re.findall(year_pattern, page_text[:2000])  # First part of page
                if years:
                    year = years[0]
                
                # Look for citations
                cite_pattern = r'([\d,]+)\s*[Cc]itation'
                cites = re.findall(cite_pattern, page_text[:2000])
                if cites:
                    citations = int(cites[0].replace(',', ''))
            except:
                pass
            
            paper_id = url.split('/')[-1]
            
            paper_info = {
                'paperId': paper_id,
                'title': title,
                'year': year,
                'citationCount': citations,
                'url': url,
                'abstract': '',
                'timestamp': datetime.now().isoformat()
            }
            
            print(f"   📅 Year: {year if year else 'N/A'} | 📊 Citations: {citations}")
            return paper_info
        
        # Method 2: Manual assistance
        print("\n   ⚠️  Couldn't automatically extract paper")
        print("   📱 Check the browser window")
        print("\n   Do you see any search results?")
        response = input("   Type 'yes' to continue anyway, 'no' to skip: ").strip().lower()
        
        if response == 'yes':
            # Get current URL and make a basic paper object
            current_url = driver.current_url
            print("   ✓ Using current page")
            
            return {
                'paperId': query.replace(' ', '-'),
                'title': query,
                'year': '',
                'citationCount': 0,
                'url': current_url,
                'abstract': '',
                'timestamp': datetime.now().isoformat()
            }
        
        return None
        
    except Exception as e:
        print(f"   ✗ Error: {e}")
        return None


def get_paper_details_and_links(paper_url):
    """Get related papers from a paper page"""
    print(f"\n   📄 Navigating to paper...")
    
    try:
        driver.get(paper_url)
        time.sleep(5)  # Give it time to load
        
        # Highlight the current paper page
        try:
            driver.execute_script("""
                document.body.style.backgroundColor = '#ffff99';
                var title = document.querySelector('h1');
                if (title) {
                    title.style.backgroundColor = '#ffff00';
                    title.style.padding = '10px';
                }
            """)
        except:
            pass
        
        # Check for CAPTCHA
        wait_for_captcha_if_needed()
        
        print("   🔗 Looking for citations and references...")
        
        # Scroll down to load more content
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight/2);")
        time.sleep(2)
        
        # Get all links on the page
        all_links = driver.find_elements(By.TAG_NAME, "a")
        related_papers = []
        seen_ids = set()
        
        for link in all_links:
            try:
                href = link.get_attribute('href')
                if not href or '/paper/' not in href:
                    continue
                
                # Skip the current paper itself
                if paper_url in href:
                    continue
                
                text = link.text.strip()
                if len(text) < 10 or len(text) > 300:
                    continue
                
                # Skip navigation
                if any(skip in text.lower() for skip in ['sign in', 'about', 'api', 'blog']):
                    continue
                
                paper_id = href.split('/')[-1]
                
                if paper_id in seen_ids:
                    continue
                seen_ids.add(paper_id)
                
                # Get metadata
                year = ""
                citations = 0
                try:
                    # Try to find parent element with more info
                    parent = link.find_element(By.XPATH, "./ancestor::div[1]")
                    parent_text = parent.text
                    
                    import re
                    year_match = re.search(r'\b(19|20)\d{2}\b', parent_text)
                    if year_match:
                        year = year_match.group(0)
                    
                    cite_match = re.search(r'([\d,]+)\s*[Cc]itation', parent_text)
                    if cite_match:
                        citations = int(cite_match.group(1).replace(',', ''))
                except:
                    pass
                
                related_papers.append({
                    'paperId': paper_id,
                    'title': text,
                    'year': year,
                    'citationCount': citations,
                    'url': href if href.startswith('http') else SEMANTICSCHOLAR_BASE + href,
                    'abstract': ''
                })
                
                if len(related_papers) >= 20:  # Limit
                    break
                    
            except:
                continue
        
        print(f"   ✓ Found {len(related_papers)} related papers")
        return "", related_papers  # Abstract not extracted here
        
    except Exception as e:
        print(f"   ✗ Error: {e}")
        return "", []


# =============================================================================
# PATHFINDING ALGORITHM
# =============================================================================

def find_paper_path(start_topic, target_topic):
    """Find a path from start to target"""
    
    print("\n" + "=" * 70)
    print(f"🎯 GOAL: Find path from '{start_topic}' to '{target_topic}'")
    print("=" * 70)
    
    # Get starting paper
    start_paper = search_paper_web(start_topic)
    if not start_paper:
        print("\n❌ Could not find starting paper")
        return None
    
    # Get target paper
    target_paper = search_paper_web(target_topic)
    if not target_paper:
        print("\n❌ Could not find target paper")
        return None
    
    # Create target embedding
    target_text = f"{target_topic} {target_paper['title']}"
    target_embedding = model.encode(target_text, convert_to_tensor=True)
    
    print(f"\n🎯 TARGET: {target_paper['title'][:60]}...")
    
    # Initialize search
    queue = []
    heapq.heappush(queue, (-0.0, start_paper, [start_paper]))
    
    visited = set([start_paper['paperId']])
    max_steps = 10
    steps = 0
    
    print("\n" + "=" * 70)
    print("🚀 STARTING NAVIGATION")
    print("=" * 70)
    
    while queue and steps < max_steps:
        neg_score, current_paper, path = heapq.heappop(queue)
        steps += 1
        
        print(f"\n{'─' * 70}")
        print(f"STEP {steps}/{max_steps}")
        print(f"{'─' * 70}")
        print(f"📄 {current_paper['title'][:65]}")
        
        # Check similarity
        current_text = f"{current_paper['title']}"
        current_embedding = model.encode(current_text, convert_to_tensor=True)
        similarity = util.cos_sim(current_embedding, target_embedding).item()
        
        print(f"   🎯 Similarity: {similarity:.4f}")
        
        # Success?
        if similarity > 0.70 or target_topic.lower() in current_paper['title'].lower():
            print("\n" + "=" * 70)
            print("✅ SUCCESS!")
            print("=" * 70)
            return path
        
        # Get related papers
        _, related_papers = get_paper_details_and_links(current_paper['url'])
        
        if not related_papers:
            print(f"   ⚠️  No related papers, continuing...")
            continue
        
        # Score them
        print(f"   🔍 Scoring {len(related_papers)} papers...")
        
        scored_papers = []
        for paper in related_papers:
            if paper['paperId'] in visited:
                continue
            
            paper_embedding = model.encode(paper['title'], convert_to_tensor=True)
            sim = util.cos_sim(paper_embedding, target_embedding).item()
            scored_papers.append((paper, sim))
        
        scored_papers.sort(key=lambda x: x[1], reverse=True)
        
        if scored_papers:
            best_paper, best_sim = scored_papers[0]
            print(f"   ⭐ Best: {best_paper['title'][:50]}... ({best_sim:.4f})")
        
        # Add to queue
        added = 0
        for paper, sim in scored_papers[:5]:
            if paper['paperId'] not in visited:
                visited.add(paper['paperId'])
                heapq.heappush(queue, (-sim, paper, path + [paper]))
                added += 1
        
        print(f"   ➕ Added {added} papers")
        time.sleep(1)
    
    return None


# =============================================================================
# MAIN
# =============================================================================

if __name__ == "__main__":
    try:
        print("\n" + "=" * 70)
        print("  📚 SEMANTIC SCHOLAR PAPER PATHFINDER")
        print("=" * 70)
        print("\n💡 Finds connections between research topics!")
        print(f"💾 Results: {STORAGE_FILE}")
        print("=" * 70)
        
        start_topic = input("\n🔵 START: ").strip()
        target_topic = input("🔴 TARGET: ").strip()
        
        if not start_topic or not target_topic:
            print("\n❌ Need both topics")
            driver.quit()
            exit(1)
        
        start_time = time.time()
        path = find_paper_path(start_topic, target_topic)
        end_time = time.time()
        
        if path:
            print("\n" + "=" * 70)
            print(f"✅ PATH FOUND! ({len(path)} papers)")
            print("=" * 70 + "\n")
            
            # Save only the path papers to file
            for i, paper in enumerate(path, 1):
                print(f"{i}. {paper['title']}")
                print(f"   🔗 {paper['url']}\n")
                save_to_file(paper, f"step_{i}")
            
            print(f"⏱️  {end_time - start_time:.1f}s")
            
            driver.get(path[-1]['url'])
        
        input("\n▶️  Press Enter to close...")
        
    except KeyboardInterrupt:
        print("\n\n👋 Stopped")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        try:
            driver.quit()
        except:
            pass
        print("✓ Done!")