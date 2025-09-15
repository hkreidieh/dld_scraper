"""
Progress Tracker for Dubai Land Scraper
Tracks which case numbers and types have been completed
"""

import json
import os
from datetime import datetime
from typing import Dict, List, Optional, Tuple


class ProgressTracker:
    """Track scraping progress across case numbers, types, and years"""

    def __init__(self, progress_file: str = "scraping_progress.json"):
        self.progress_file = progress_file
        self.progress_data = self.load_progress()

    def load_progress(self) -> Dict:
        """Load existing progress from file"""
        if os.path.exists(self.progress_file):
            try:
                with open(self.progress_file, 'r') as f:
                    data = json.load(f)
                    print(f"📊 Loaded existing progress from {self.progress_file}")
                    return data
            except Exception as e:
                print(f"⚠️ Error loading progress file: {e}")
                return self.create_new_progress()
        else:
            return self.create_new_progress()

    def create_new_progress(self) -> Dict:
        """Create a new progress tracking structure"""
        return {
            "metadata": {
                "created_at": datetime.now().isoformat(),
                "last_updated": datetime.now().isoformat(),
                "total_searches": 0,
                "total_results": 0,
                "total_errors": 0
            },
            "case_numbers": {},
            "current_position": {
                "case_number_index": 0,
                "case_number": None,
                "case_type_index": 0,
                "case_type": None,
                "year_index": 0,
                "year": None
            },
            "completed_searches": [],
            "failed_searches": [],
            "statistics": {}
        }

    def save_progress(self):
        """Save progress to file"""
        self.progress_data["metadata"]["last_updated"] = datetime.now().isoformat()
        try:
            with open(self.progress_file, 'w') as f:
                json.dump(self.progress_data, f, indent=2)
            print(f"💾 Progress saved to {self.progress_file}")
        except Exception as e:
            print(f"⚠️ Error saving progress: {e}")

    def mark_search_complete(self, case_number: int, case_type: str, year: int,
                            results_count: int = 0, status: str = "completed"):
        """Mark a specific search as complete"""
        # Create nested structure if it doesn't exist
        if str(case_number) not in self.progress_data["case_numbers"]:
            self.progress_data["case_numbers"][str(case_number)] = {}

        if str(year) not in self.progress_data["case_numbers"][str(case_number)]:
            self.progress_data["case_numbers"][str(case_number)][str(year)] = {}

        # Mark this specific combination as complete
        self.progress_data["case_numbers"][str(case_number)][str(year)][case_type] = {
            "status": status,
            "completed_at": datetime.now().isoformat(),
            "results_count": results_count
        }

        # Update statistics
        self.progress_data["metadata"]["total_searches"] += 1
        self.progress_data["metadata"]["total_results"] += results_count

        if status == "failed":
            self.progress_data["metadata"]["total_errors"] += 1
            self.progress_data["failed_searches"].append({
                "case_number": case_number,
                "case_type": case_type,
                "year": year,
                "timestamp": datetime.now().isoformat()
            })
        else:
            self.progress_data["completed_searches"].append({
                "case_number": case_number,
                "case_type": case_type,
                "year": year,
                "results_count": results_count,
                "timestamp": datetime.now().isoformat()
            })

        self.save_progress()

    def is_search_complete(self, case_number: int, case_type: str, year: int) -> bool:
        """Check if a specific search has been completed"""
        case_num_str = str(case_number)
        year_str = str(year)

        if case_num_str not in self.progress_data["case_numbers"]:
            return False

        if year_str not in self.progress_data["case_numbers"][case_num_str]:
            return False

        if case_type not in self.progress_data["case_numbers"][case_num_str][year_str]:
            return False

        return self.progress_data["case_numbers"][case_num_str][year_str][case_type].get("status") == "completed"

    def is_case_number_complete(self, case_number: int, case_types: List[str], years: List[int]) -> bool:
        """Check if all case types and years for a case number are complete"""
        for year in years:
            for case_type in case_types:
                if not self.is_search_complete(case_number, case_type, year):
                    return False
        return True

    def get_next_search(self, case_numbers: List[int], case_types: List[str],
                        years: List[int]) -> Optional[Tuple[int, str, int]]:
        """Get the next search to perform"""
        for case_number in case_numbers:
            for year in years:
                for case_type in case_types:
                    if not self.is_search_complete(case_number, case_type, year):
                        return (case_number, case_type, year)
        return None

    def update_position(self, case_number: int, case_type: str, year: int,
                       case_number_index: int = 0, case_type_index: int = 0, year_index: int = 0):
        """Update current position for resume capability"""
        self.progress_data["current_position"] = {
            "case_number_index": case_number_index,
            "case_number": case_number,
            "case_type_index": case_type_index,
            "case_type": case_type,
            "year_index": year_index,
            "year": year,
            "updated_at": datetime.now().isoformat()
        }
        self.save_progress()

    def get_resume_position(self) -> Dict:
        """Get the position to resume from"""
        return self.progress_data.get("current_position", {})

    def get_incomplete_case_numbers(self, case_numbers: List[int], case_types: List[str],
                                   years: List[int]) -> List[int]:
        """Get list of case numbers that still need processing"""
        incomplete = []
        for case_number in case_numbers:
            if not self.is_case_number_complete(case_number, case_types, years):
                incomplete.append(case_number)
        return incomplete

    def get_statistics(self) -> Dict:
        """Get scraping statistics"""
        stats = self.progress_data["metadata"].copy()

        # Calculate completion percentage if we have case numbers
        case_numbers = self.progress_data.get("case_numbers", {})
        if case_numbers:
            total_case_numbers = len(case_numbers)
            completed_case_numbers = sum(
                1 for cn_data in case_numbers.values()
                if all(
                    ct_data.get("status") == "completed"
                    for year_data in cn_data.values()
                    for ct_data in year_data.values()
                )
            )
            stats["completion_percentage"] = (completed_case_numbers / total_case_numbers * 100) if total_case_numbers > 0 else 0
            stats["completed_case_numbers"] = completed_case_numbers
            stats["total_case_numbers"] = total_case_numbers

        return stats

    def reset_progress(self):
        """Reset all progress (use with caution!)"""
        self.progress_data = self.create_new_progress()
        self.save_progress()
        print("🔄 Progress has been reset")

    def print_summary(self):
        """Print a summary of the current progress"""
        stats = self.get_statistics()
        print("\n" + "="*60)
        print("📊 SCRAPING PROGRESS SUMMARY")
        print("="*60)
        print(f"Total Searches Completed: {stats.get('total_searches', 0)}")
        print(f"Total Results Found: {stats.get('total_results', 0)}")
        print(f"Total Errors: {stats.get('total_errors', 0)}")

        if 'completion_percentage' in stats:
            print(f"Case Numbers Completed: {stats['completed_case_numbers']}/{stats['total_case_numbers']} ({stats['completion_percentage']:.1f}%)")

        print(f"Last Updated: {stats.get('last_updated', 'Never')}")
        print("="*60 + "\n")