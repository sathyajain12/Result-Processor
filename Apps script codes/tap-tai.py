import pandas as pd
import numpy as np
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import os
import tkinter as tk
from tkinter import filedialog, ttk, messagebox
from tkinter.scrolledtext import ScrolledText
import threading
import sys
from io import StringIO
import time
from PIL import Image, ImageTk, ImageDraw, ImageFilter
import json
from datetime import datetime
import subprocess
import platform

class RedirectText:
    def __init__(self, text_widget):
        self.text_widget = text_widget
        self.buffer = StringIO()

    def write(self, string):
        self.buffer.write(string)
        self.text_widget.configure(state="normal")
        self.text_widget.insert("end", string)
        self.text_widget.see("end")
        self.text_widget.configure(state="disabled")

    def flush(self):
        pass

def open_word_document(file_path):
    """Open the generated Word document using the default application"""
    try:
        if platform.system() == 'Darwin':  # macOS
            subprocess.call(('open', file_path))
        elif platform.system() == 'Windows':  # Windows
            os.startfile(file_path)
        else:  # Linux
            subprocess.call(('xdg-open', file_path))
        print(f"Opened document: {file_path}")
        return True
    except Exception as e:
        print(f"Could not open document automatically: {str(e)}")
        return False

def create_document_path(excel_file, year, semester, month, campus, report_type):
    """Create the path for the generated document"""
    excel_dir = os.path.dirname(excel_file)
    
    # Clean strings for filename
    safe_campus = campus.replace(' ', '_')
    safe_month = month.replace(' ', '_')
    safe_semester = semester.replace(' ', '_').replace(',', '-')
    
    filename = f"{report_type}_List_{safe_campus}_{safe_month}_{year}_{safe_semester}.docx"
    return os.path.join(excel_dir, filename)

def clean_numeric_value(value, default=0.0):
    """Clean and convert numeric values, handling errors and non-numeric data"""
    if pd.isna(value):
        return default
    
    # Convert to string first
    str_val = str(value).strip().upper()
    
    # Handle specific error cases and failed students
    if str_val in ['ERROR:#N/A', 'FAIL', 'ERROR', 'N/A', '#N/A', '', 'NULL', 'FAILED', 'F']:
        return default
    
    try:
        return float(str_val)
    except (ValueError, TypeError):
        return default

def is_failed_student(row, required_cols, check_previous_gpa=True):
    """Check if student has failed (should be excluded from awards).

    TAP/CTAP are awarded purely on current-semester GPA, so a student who
    failed a previous semester but tops the current GPA must still be
    eligible - pass check_previous_gpa=False for those report types so the
    previous_gpa column doesn't disqualify them.
    """
    # Check common fail indicators in any relevant column
    fail_indicators = ['FAIL', 'FAILED', 'F', 'ERROR:#N/A']

    # DEBUG: Print what keys we're looking for
    # print(f"DEBUG is_failed_student: required_cols keys = {list(required_cols.keys())}")

    cols_to_check = ['current_gpa', 'weighted_average']
    if check_previous_gpa:
        cols_to_check.append('previous_gpa')

    for col_key in cols_to_check:
        if col_key in required_cols:
            col_name = required_cols[col_key]
            if col_name in row:
                val_str = str(row[col_name]).strip().upper()
                if val_str in fail_indicators:
                    return True
    
    # Also check if current GPA is 0 or very low (likely indicates failure)
    if 'current_gpa' in required_cols:
        try:
            current_gpa = clean_numeric_value(row[required_cols['current_gpa']])
            if current_gpa <= 0:
                return True
        except Exception as e:
            # DEBUG: Print any errors
            # print(f"DEBUG is_failed_student error: {e}")
            pass
    
    return False

def is_first_semester(semester):
    """Check if this is a first semester (TAI not applicable)"""
    if pd.isna(semester):
        return False
    
    semester_str = str(semester).strip().upper()
    
    # First semester patterns
    first_semester_patterns = ['I', '1', 'FIRST', '1ST', 'SEM1', 'SEMESTER1', 'SEM I', 'SEMESTER I']
    
    return semester_str in first_semester_patterns

def populate_doc_template(excel_file, year, semester, month, campus, programs, save_path, report_type):
    """Generate the Word document with proper SSSIHL formatting"""
    try:
        print(f"📊 Loading Excel file: {excel_file}")
        
        # Load the Excel data
        df = pd.read_excel(excel_file)
        df.columns = [str(col) for col in df.columns]
        
        print(f"📈 Loaded {len(df)} records from Excel file")
        print(f"📝 Columns: {list(df.columns)}")
        print(f"📝 Column types: {[type(col).__name__ for col in df.columns]}")
        
        # FIXED COLUMN MAPPING - Use exact column names from Excel with debugging
        required_cols = {}
        
        # First, let's see what we actually have
        available_cols = list(df.columns)
        print(f"🔍 Available columns in Excel:")
        for i, col in enumerate(available_cols):
            print(f"   {i}: '{col}' (type: {type(col).__name__}, repr: {repr(col)})")
        
        # Map columns with exact matching and fallback
        column_mappings = {
            'program': ['Program'],
            'campus': ['Campus'], 
            'semester': ['Semester'],
            'regd_no': ['Regd No'],
            'name': ['Name'],
            'current_gpa': ['CURRENT_GPA'],
            'previous_gpa': ['PREVIOUS_GPA'],
            'difference': ['DIFFERENCE'],
            'weighted_average': ['Weighted Average'],
            'letter_grade': ['LG']
        }

        # Keys that are nice-to-have but shouldn't abort report generation if missing
        optional_column_keys = {'letter_grade'}

        # Find each required column
        for req_key, possible_names in column_mappings.items():
            found = False
            for possible_name in possible_names:
                if possible_name in df.columns:
                    required_cols[req_key] = possible_name
                    print(f"✅ Mapped '{possible_name}' → {req_key}")
                    found = True
                    break

            if not found:
                print(f"❌ Could not find column for {req_key}. Tried: {possible_names}")
                # Try fuzzy matching
                for col in df.columns:
                    col_str = str(col).strip()
                    if any(name.lower() in col_str.lower() or col_str.lower() in name.lower()
                           for name in possible_names):
                        required_cols[req_key] = col
                        print(f"🔧 Fuzzy matched '{col}' → {req_key}")
                        found = True
                        break

                if not found:
                    if req_key in optional_column_keys:
                        print(f"⚠️ Optional column '{req_key}' not found - continuing without it")
                    else:
                        raise Exception(f"Cannot find required column for '{req_key}'. Available columns: {list(df.columns)}")
        
        print(f"🗺️ Final column mapping: {required_cols}")
        
        # DEBUG: Verify all required keys exist
        print(f"🔍 Debug - Checking required_cols keys:")
        for key in ['program', 'campus', 'semester', 'regd_no', 'name', 'current_gpa', 'previous_gpa', 'difference', 'weighted_average']:
            if key in required_cols:
                print(f"   ✅ {key} → '{required_cols[key]}'")
            else:
                print(f"   ❌ Missing key: {key}")
                raise Exception(f"Missing required column mapping for key: {key}")
        
        # Create Word document
        doc = Document()
        
        # Add page numbers in the footer
        section = doc.sections[0]
        footer = section.footer
        paragraph = footer.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        
        # Add spacing to make footer larger
        paragraph.paragraph_format.space_before = Pt(12)
        paragraph.paragraph_format.space_after = Pt(12)
        
        # Create the page number field
        run = paragraph.add_run("Page ")
        run.font.name = 'Times New Roman'
        run.font.size = Pt(9)
        
        # Add current page number
        run = paragraph.add_run()
        fldChar1 = OxmlElement('w:fldChar')
        fldChar1.set(qn('w:fldCharType'), 'begin')
        instrText = OxmlElement('w:instrText')
        instrText.set(qn('xml:space'), 'preserve')
        instrText.text = 'PAGE'
        fldChar2 = OxmlElement('w:fldChar')
        fldChar2.set(qn('w:fldCharType'), 'end')
        run._r.append(fldChar1)
        run._r.append(instrText)
        run._r.append(fldChar2)
        run.font.name = 'Times New Roman'
        run.font.size = Pt(9)
        
        # Add " of "
        run = paragraph.add_run(" of ")
        run.font.name = 'Times New Roman'
        run.font.size = Pt(9)
        
        # Add total pages
        run = paragraph.add_run()
        fldChar1 = OxmlElement('w:fldChar')
        fldChar1.set(qn('w:fldCharType'), 'begin')
        instrText = OxmlElement('w:instrText')
        instrText.set(qn('xml:space'), 'preserve')
        instrText.text = 'NUMPAGES'
        fldChar2 = OxmlElement('w:fldChar')
        fldChar2.set(qn('w:fldCharType'), 'end')
        run._r.append(fldChar1)
        run._r.append(instrText)
        run._r.append(fldChar2)
        run.font.name = 'Times New Roman'
        run.font.size = Pt(9)
        
        # Set margins
        section.top_margin = Cm(1.27)
        section.bottom_margin = Cm(1)
        section.left_margin = Cm(1)
        section.right_margin = Cm(1)
        
        # Title Section
        title = doc.add_paragraph()
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = title.add_run("Sri Sathya Sai Institute of Higher Learning")
        run.bold = True
        run.font.size = Pt(20)
        run.font.name = 'Times New Roman'
        title.paragraph_format.space_after = Pt(0)
        
        # Subtitle
        title = doc.add_paragraph()
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = title.add_run("(Deemed to be University)")
        run.bold = True
        run.font.size = Pt(15)
        run.font.name = 'Times New Roman'
        title.paragraph_format.space_after = Pt(0)
        
        # Address
        subtitle = doc.add_paragraph()
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = subtitle.add_run("Vidyagiri, Prasanthi Nilayam-515134")
        run.bold = True
        run.font.size = Pt(14)
        run.font.name = 'Times New Roman'
        run.font.color.rgb = RGBColor(0, 0, 0)
        
        # Report type title
        report_titles = {
            "TAI": "TOP ACADEMIC IMPROVEMENTS (TAI) LIST \n HIGHEST IMPROVEMENT IN GPA",
            "TAP": "TOP ACADEMIC PERFORMANCE (TAP) LIST \n HIGHEST GPA ACHIEVERS",
            "CTAP": "CAMPUS TOP ACADEMIC PERFORMANCE (CTAP) LIST \n CAMPUS WIDE HIGHEST GPA ACHIEVERS",
            "NO_TAI": "PROGRAMS WITH NO TAI AWARDS \n ANALYSIS REPORT"
        }
        
        subtitle = doc.add_paragraph()
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = subtitle.add_run(report_titles.get(report_type, "ACADEMIC EXCELLENCE LIST"))
        run.bold = True
        run.font.size = Pt(16)
        run.font.name = 'Times New Roman'
        
        # Grey Strip Section
        grey_section = doc.add_paragraph()
        grey_section_format = grey_section.paragraph_format
        grey_section_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        shading_element = OxmlElement("w:shd")
        shading_element.set(qn("w:val"), "clear")
        shading_element.set(qn("w:color"), "auto")
        shading_element.set(qn("w:fill"), "D9D9D9")
        grey_section._element.get_or_add_pPr().append(shading_element)
        
        tab_stops = grey_section_format.tab_stops
        right_tab_position = section.page_width - section.right_margin - Cm(1.0)
        tab_stops.add_tab_stop(right_tab_position, WD_ALIGN_PARAGRAPH.RIGHT)
        
        # Add examination text
        run_left = grey_section.add_run(f"{month} {year} Examinations")
        run_left.font.size = Pt(14)
        run_left.font.name = 'Times New Roman'
        run_left.bold = True
        run_left.font.color.rgb = RGBColor(0, 0, 0)
        
        # Add campus text
        run_right = grey_section.add_run("\t" + f"{campus} Campus")
        run_right.font.size = Pt(14)
        run_right.font.name = 'Times New Roman'
        run_right.bold = True
        run_right.font.color.rgb = RGBColor(0, 0, 0)
        
        grey_section_format.left_indent = Cm(-0.25)
        grey_section_format.right_indent = Cm(-0.25)
        grey_section_format.space_before = Pt(6)
        grey_section_format.space_after = Pt(6)
        
        # Create table with different column counts based on report type
        if report_type == "TAP" or report_type == "CTAP":
            table = doc.add_table(rows=1, cols=6)  # TAP and CTAP have 6 columns (incl. Letter Grade)
        else:
            table = doc.add_table(rows=1, cols=7)  # TAI has 7 columns
        
        table.alignment = WD_ALIGN_PARAGRAPH.CENTER
        table.style = 'Table Grid'
        table.allow_autofit = True
        
        # Set table properties to repeat header row
        tblPr = table._element.xpath('w:tblPr')[0]
        tblHeader = OxmlElement('w:tblHeader')
        tblPr.append(tblHeader)
        
        tr = table.rows[0]._tr
        trPr = tr.get_or_add_trPr()
        tblHeader = OxmlElement('w:tblHeader')
        trPr.append(tblHeader)
        
        # Calculate column widths
        try:
            name_col = required_cols['name']
            if name_col in df.columns:
                max_name_length = df[name_col].astype(str).str.len().max()
            else:
                max_name_length = 30
        except:
            max_name_length = 30
        
        char_to_cm = 0.25
        name_width = max(0.44, min(0.6, max_name_length * char_to_cm / 17))
        
        # Headers based on report type
        hdr_cells = table.rows[0].cells
        if report_type == "TAI":
            headers = ['Sl. No.', 'Regd. No.', 'Name', 'Current\nGPA', 'Previous\nGPA', 'Impr.', 'Current Semester']
            widths = [0.04, 0.12, name_width, 0.03, 0.03, 0.01, 0.11]
        elif report_type == "TAP" or report_type == "CTAP":
            headers = ['Sl.No.', 'Regd.No.', 'Name', 'Highest GPA', 'Letter\nGrade', 'Current Semester']
            widths = [0.04, 0.12, name_width, 0.08, 0.07, 0.12]
        
        for i, (header, width) in enumerate(zip(headers, widths)):
            cell = hdr_cells[i]
            cell.text = header
            paragraph = cell.paragraphs[0]
            
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if header == 'Name':
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            
            # Add vertical centering
            tc_pr = cell._element.get_or_add_tcPr()
            vertical_alignment = OxmlElement('w:vAlign')
            vertical_alignment.set(qn('w:val'), 'center')
            tc_pr.append(vertical_alignment)
            
            run = paragraph.runs[0]
            run.font.size = Pt(11)
            run.bold = True
            run.font.name = 'Times New Roman'
            
            cell.width = Cm(width * 17)
            
            # Add cell shading for header
            cell_shading = OxmlElement("w:shd")
            cell_shading.set(qn("w:val"), "clear")
            cell_shading.set(qn("w:fill"), "BFBFBF")
            tc_pr.append(cell_shading)
            
            # Add borders
            borders = OxmlElement('w:tcBorders')
            for border in ['top', 'left', 'bottom', 'right']:
                border_element = OxmlElement(f'w:{border}')
                border_element.set(qn('w:val'), 'single')
                border_element.set(qn('w:sz'), '2')
                border_element.set(qn('w:space'), '0')
                border_element.set(qn('w:color'), '000000')
                borders.append(border_element)
            tc_pr.append(borders)
        
        table.style = None
        
        # Process data based on report type
        print("🔍 Processing student data...")
        
        # Filter data
        filtered_df = df.copy()
        
        # Filter by campus if specified
        if campus.upper() != "ALL CAMPUSES":
            filtered_df = filtered_df[filtered_df[required_cols['campus']].str.upper() == campus.upper()]
            print(f"🏛️ Filtered to {len(filtered_df)} records for campus: {campus}")
        
        # Parse semester list
        semester_list = [s.strip() for s in semester.split(',')]
        print(f"📅 Processing semesters: {semester_list}")
        
        # Serial number counter
        sl_no_counter = 1
        
        # Track total students added for reporting
        total_students_added = 0
        
        # Pre-filter semesters to only include those with actual content
        valid_semesters = []
        
        for current_semester in semester_list:
            current_semester = current_semester.upper()
            
            # Filter data for current semester
            semester_data = filtered_df.copy()
            semester_data = semester_data[semester_data[required_cols['semester']].str.upper() == current_semester]
            
            if len(semester_data) == 0:
                print(f"📅 Skipping {current_semester} - no records found")
                continue
                
            # Check if this semester will have any content
            semester_has_content = False
            
            if report_type == "CTAP":
                # Check for CTAP content
                if len(semester_data) > 0:
                    ctap_data = semester_data.dropna(subset=[required_cols['current_gpa']])
                    ctap_data = ctap_data[~ctap_data.apply(lambda row: is_failed_student(row, required_cols, check_previous_gpa=False), axis=1)]
                    if not ctap_data.empty:
                        ctap_data = ctap_data.copy()
                        ctap_data['current_gpa_clean'] = ctap_data[required_cols['current_gpa']].apply(clean_numeric_value)
                        eligible_ctap = ctap_data[ctap_data['current_gpa_clean'] >= 6.0]
                        if not eligible_ctap.empty:
                            # Find if there are actual winners
                            max_campus_gpa = eligible_ctap['current_gpa_clean'].max()
                            top_campus_gpa_students = eligible_ctap[eligible_ctap['current_gpa_clean'] == max_campus_gpa]
                            if len(top_campus_gpa_students) > 1:
                                top_campus_gpa_students = top_campus_gpa_students.copy()
                                top_campus_gpa_students['weighted_avg_clean'] = top_campus_gpa_students[required_cols['weighted_average']].apply(clean_numeric_value)
                                max_weighted_avg = top_campus_gpa_students['weighted_avg_clean'].max()
                                final_winners = top_campus_gpa_students[top_campus_gpa_students['weighted_avg_clean'] == max_weighted_avg]
                            else:
                                final_winners = top_campus_gpa_students
                            
                            if not final_winners.empty:
                                semester_has_content = True
            else:
                # Check for TAI/TAP content - count actual programs with data
                unique_programs = set(programs)
                programs_with_data = 0
                
                for program in unique_programs:
                    program_data = semester_data.copy()
                    program_data = program_data[program_data[required_cols['program']].str.upper() == program.upper()]
                    
                    if len(program_data) >= 2:  # Minimum class size requirement
                        # Detailed eligibility check
                        try:
                            if report_type == "TAI":
                                print(f"         🔍 DEBUG: Starting TAI content validation for {program}")
                                print(f"         🔍 DEBUG: required_cols keys: {list(required_cols.keys())}")
                                print(f"         🔍 DEBUG: program_data columns: {list(program_data.columns)}")
                                
                                required_gpa_cols = [required_cols['current_gpa'], required_cols['previous_gpa'], required_cols['difference']]
                                program_data_temp = program_data.dropna(subset=required_gpa_cols)
                                program_data_temp = program_data_temp[~program_data_temp.apply(lambda row: is_failed_student(row, required_cols), axis=1)]
                                
                                # FIX: Use lowercase 'semester' key consistently and add error handling
                                if 'semester' not in required_cols:
                                    print(f"         ❌ ERROR: 'semester' key not found in required_cols")
                                    print(f"         🔍 Available keys: {list(required_cols.keys())}")
                                    continue
                                    
                                semester_col_name = required_cols['semester']  # This should be 'Semester'
                                print(f"         🔍 DEBUG: Using semester column '{semester_col_name}' for first semester check")
                                
                                if semester_col_name not in program_data_temp.columns:
                                    print(f"         ❌ ERROR: Column '{semester_col_name}' not found in program_data_temp")
                                    print(f"         🔍 Available columns: {list(program_data_temp.columns)}")
                                    print(f"         🔍 Original program_data columns: {list(program_data.columns)}")
                                    print(f"         ⚠️  Continuing without first semester filtering for content validation")
                                    # Use original program_data instead of filtered one for semester check
                                    if semester_col_name in program_data.columns:
                                        # Apply first semester filter to original data
                                        first_sem_mask = ~program_data[semester_col_name].apply(is_first_semester)
                                        # Get indices that pass first semester filter
                                        valid_indices = program_data[first_sem_mask].index
                                        # Apply this filter to our already-filtered data
                                        program_data_temp = program_data_temp[program_data_temp.index.isin(valid_indices)]
                                    else:
                                        print(f"         ❌ Column '{semester_col_name}' not even in original data!")
                                        continue
                                else:
                                    program_data_temp = program_data_temp[~program_data_temp[semester_col_name].apply(is_first_semester)]
                                if not program_data_temp.empty:
                                    program_data_temp = program_data_temp.copy()
                                    program_data_temp['improvement'] = program_data_temp[required_cols['difference']].apply(clean_numeric_value)
                                    eligible_data = program_data_temp[program_data_temp['improvement'] >= 0.5]
                                    if not eligible_data.empty:
                                        programs_with_data += 1
                                        print(f"         ✅ TAI content found for {program}")
                            elif report_type == "TAP":
                                program_data_temp = program_data.dropna(subset=[required_cols['current_gpa']])
                                program_data_temp = program_data_temp[~program_data_temp.apply(lambda row: is_failed_student(row, required_cols, check_previous_gpa=False), axis=1)]
                                if not program_data_temp.empty:
                                    program_data_temp = program_data_temp.copy()
                                    program_data_temp['current_gpa_clean'] = program_data_temp[required_cols['current_gpa']].apply(clean_numeric_value)
                                    eligible_data = program_data_temp[program_data_temp['current_gpa_clean'] >= 6.0]
                                    if not eligible_data.empty:
                                        programs_with_data += 1
                        except Exception as e:
                            print(f"         ❌ ERROR in content validation for {program}: {e}")
                            print(f"         🔍 Error type: {type(e).__name__}")
                            import traceback
                            traceback.print_exc()
                            continue
                
                if programs_with_data > 0:
                    semester_has_content = True
            
            # Only add semesters that have actual content
            if semester_has_content:
                valid_semesters.append(current_semester)
                print(f"📅 {current_semester} - HAS CONTENT ✅")
            else:
                print(f"📅 {current_semester} - NO CONTENT ❌ (skipping)")
        
        # If no valid semesters, stop processing
        if not valid_semesters:
            print(f"⚠️ No semesters with valid content found. Document will have headers only.")
            # Still save the document with headers but no student data
            doc.save(save_path)
            return save_path
        
        print(f"📋 Processing {len(valid_semesters)} semesters with content: {valid_semesters}")
        
        # Process each valid semester - NO AUTOMATIC PAGE BREAKS
        for i, current_semester in enumerate(valid_semesters):
            print(f"\n📚 Processing Semester: {current_semester} ({i+1}/{len(valid_semesters)})")
            
            # Filter data for current semester
            semester_data = filtered_df.copy()
            semester_data = semester_data[semester_data[required_cols['semester']].str.upper() == current_semester]
            
            print(f"   📊 Found {len(semester_data)} records for {current_semester}")
            
            # ONLY add page break if this is NOT the first semester AND we have confirmed this semester has content
            # AND this is not the last semester
            if i > 0 and i < len(valid_semesters) - 1:  # Changed condition here
                paragraph = doc.add_paragraph()
                run = paragraph.add_run()
                run.add_break(WD_BREAK.PAGE)
                print(f"   📄 Added page break before {current_semester}")
            
            # Add semester header row
            row = table.add_row()
            row.cells[0].text = f"Awarded for the Semester: {current_semester}"
            
            # Merge cells based on report type - FIXED FOR ALL TYPES
            if report_type == "TAI":
                row.cells[0].merge(row.cells[6])  # TAI has 7 columns (0-6)
            else:  # TAP or CTAP
                row.cells[0].merge(row.cells[5])  # TAP and CTAP have 6 columns (0-5)
            
            row.cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = row.cells[0].paragraphs[0].runs[0]
            run.font.size = Pt(14)
            run.bold = True
            run.font.name = 'Times New Roman'
            
            para = row.cells[0].paragraphs[0]
            para.paragraph_format.space_before = Pt(12)
            para.paragraph_format.space_after = Pt(12)
            
            if report_type == "CTAP":
                # CTAP: Campus-wide top performers (not program-wise)
                print(f"   🎯 Processing CTAP (Campus-wide Top Performers)")
                
                if len(semester_data) > 0:
                    # Remove students with missing GPA
                    ctap_data = semester_data.dropna(subset=[required_cols['current_gpa']])
                    print(f"      📊 After removing missing GPA: {len(ctap_data)} students")
                    
                    # Remove failed students
                    before_fail_filter = len(ctap_data)
                    ctap_data = ctap_data[~ctap_data.apply(lambda row: is_failed_student(row, required_cols, check_previous_gpa=False), axis=1)]
                    print(f"      📊 After removing failed students: {len(ctap_data)} students (removed {before_fail_filter - len(ctap_data)})")
                    
                    # Clean numeric values
                    ctap_data = ctap_data.copy()
                    ctap_data['current_gpa_clean'] = ctap_data[required_cols['current_gpa']].apply(clean_numeric_value)
                    
                    print(f"      📈 Campus GPA Analysis:")
                    print(f"          Min GPA: {ctap_data['current_gpa_clean'].min():.1f}")
                    print(f"          Max GPA: {ctap_data['current_gpa_clean'].max():.1f}")
                    
                    # Official Requirement: Minimum GPA of 6.0 (A Grade) 
                    eligible_ctap = ctap_data[ctap_data['current_gpa_clean'] >= 6.0]
                    print(f"          Students with >= 6.0 GPA (A Grade): {len(eligible_ctap)}")
                    
                    if not eligible_ctap.empty:
                        # Find campus-wide highest GPA
                        max_campus_gpa = eligible_ctap['current_gpa_clean'].max()
                        top_campus_gpa_students = eligible_ctap[eligible_ctap['current_gpa_clean'] == max_campus_gpa]
                        
                        # Official Rule: Use weighted average combined percentage for tie-breaking
                        if len(top_campus_gpa_students) > 1:
                            print(f"      🔄 Campus tie-breaking required: {len(top_campus_gpa_students)} students with GPA {max_campus_gpa:.1f}")
                            top_campus_gpa_students = top_campus_gpa_students.copy()
                            top_campus_gpa_students['weighted_avg_clean'] = top_campus_gpa_students[required_cols['weighted_average']].apply(clean_numeric_value)
                            max_weighted_avg = top_campus_gpa_students['weighted_avg_clean'].max()
                            top_campus_students = top_campus_gpa_students[top_campus_gpa_students['weighted_avg_clean'] == max_weighted_avg]
                            top_campus_students = top_campus_students.sort_values([required_cols['name']], ascending=[True])
                            print(f"      ✨ Campus Winner: GPA {max_campus_gpa:.1f}, Weighted Avg {max_weighted_avg:.2f} - {len(top_campus_students)} student(s)")
                        else:
                            top_campus_students = top_campus_gpa_students.sort_values([required_cols['name']], ascending=[True])
                            print(f"      ✨ Campus Winner: GPA {max_campus_gpa:.1f} - {len(top_campus_students)} student(s)")
                        
                        # Group winners by program for display (like TAP)
                        programs_with_winners = {}
                        for _, student in top_campus_students.iterrows():
                            program = student.get(required_cols.get('program', ''), 'Unknown Program')
                            if program not in programs_with_winners:
                                programs_with_winners[program] = []
                            programs_with_winners[program].append(student)
                        
                        # Only add content if we actually have winners
                        if programs_with_winners:
                            # Display grouped by program (like TAP format)
                            for program, students in programs_with_winners.items():
                                if students:  # Double-check that we have students
                                    # Add program header
                                    program_row = table.add_row()
                                    program_row.cells[0].text = program
                                    program_row.cells[0].merge(program_row.cells[5])  # CTAP has 6 columns like TAP
                                    
                                    para = program_row.cells[0].paragraphs[0]
                                    run = para.runs[0]
                                    run.bold = True
                                    run.font.name = 'Times New Roman'
                                    run.font.size = Pt(12)
                                    para.alignment = WD_ALIGN_PARAGRAPH.LEFT
                                    
                                    # Add students from this program
                                    for student in students:
                                        row_cells = table.add_row().cells
                                        
                                        row_cells[0].text = str(sl_no_counter)
                                        row_cells[1].text = str(student.get(required_cols.get('regd_no', ''), 'N/A'))
                                        row_cells[2].text = str(student.get(required_cols.get('name', ''), 'N/A'))
                                        row_cells[3].text = f"{student.get('current_gpa_clean', 0):.1f}"
                                        row_cells[4].text = str(student.get(required_cols.get('letter_grade', ''), 'N/A'))
                                        row_cells[5].text = str(student.get(required_cols.get('semester', ''), 'N/A'))

                                        # Format cells
                                        for idx, cell in enumerate(row_cells):
                                            alignment = WD_ALIGN_PARAGRAPH.LEFT if idx == 2 else WD_ALIGN_PARAGRAPH.CENTER
                                            cell.paragraphs[0].alignment = alignment
                                            run = cell.paragraphs[0].runs[0]
                                            run.font.size = Pt(12)
                                            run.font.name = 'Times New Roman'
                                        
                                        sl_no_counter += 1
                                        total_students_added += 1
                    else:
                        print(f"      ⚠️ No students meet CTAP criteria (min 6.0 GPA)")
            else:
                # TAI and TAP: Program-wise processing
                # Custom sort for programs (B.Ed. with M programs)
                def custom_sort_key(program):
                    if str(program).upper() == "B.ED.":
                        return "M" + str(program)
                    return str(program).upper()
                
                unique_programs = set(programs)
                sorted_programs = sorted(unique_programs, key=custom_sort_key)
                
                print(f"   📚 Processing {len(sorted_programs)} programs: {sorted_programs}")
                
                for program in sorted_programs:
                    print(f"      📖 Processing program: {program}")
                    
                    # Filter data for current program
                    program_data = semester_data.copy()
                    program_data = program_data[program_data[required_cols['program']].str.upper() == program.upper()]
                    
                    if len(program_data) == 0:
                        print(f"         ⚠️ No data found for program: {program}")
                        continue
                    
                    # Apply report type criteria per official SSSIHL guidelines
                    if report_type == "TAI":
                        print(f"         🔍 Starting TAI analysis for {len(program_data)} students")
                        
                        # OFFICIAL REQUIREMENT: Check minimum class size FIRST (before any filtering)
                        total_class_size = len(program_data)
                        if total_class_size < 2:
                            print(f"         ❌ Class size: {total_class_size} students - Official requirement: minimum 2 students in class")
                            continue
                        else:
                            print(f"         ✅ Class size: {total_class_size} students - Meets minimum requirement")
                        
                        # Remove students with missing GPAs
                        required_gpa_cols = [required_cols['current_gpa'], required_cols['previous_gpa'], required_cols['difference']]
                        print(f"         🔍 DEBUG: Filtering missing GPAs. Before: {len(program_data)} rows, {len(program_data.columns)} columns")
                        program_data = program_data.dropna(subset=required_gpa_cols)
                        print(f"         📊 After removing missing GPA/Difference: {len(program_data)} students, {len(program_data.columns)} columns")
                        
                        if program_data.empty:
                            print(f"         ⚠️  No students remain after GPA filtering")
                            continue
                        
                        # Remove failed students
                        before_fail_filter = len(program_data)
                        print(f"         🔍 DEBUG: Before failed student filter: {len(program_data)} rows, columns: {list(program_data.columns)}")
                        failed_mask = program_data.apply(lambda row: is_failed_student(row, required_cols), axis=1)
                        program_data = program_data[~failed_mask]
                        print(f"         📊 After removing failed students: {len(program_data)} students (removed {before_fail_filter - len(program_data)})")
                        
                        if program_data.empty:
                            print(f"         ⚠️  No students remain after failed student filtering")
                            continue
                        
                        # OFFICIAL REQUIREMENT: TAI not applicable to first semester students
                        # FIX: Add proper column checking before accessing semester data
                        before_first_sem_filter = len(program_data)
                        semester_col_name = required_cols['semester']  # This should return 'Semester'
                        print(f"         🔍 DEBUG: Filtering first semester using column '{semester_col_name}'")
                        print(f"         🔍 DEBUG: program_data columns after filtering: {list(program_data.columns)}")
                        
                        # Check if semester column still exists after filtering
                        if semester_col_name not in program_data.columns:
                            print(f"         ❌ ERROR: Column '{semester_col_name}' missing after filtering!")
                            print(f"         🔍 Available columns: {list(program_data.columns)}")
                            print(f"         🔍 DataFrame shape: {program_data.shape}")
                            print(f"         ⚠️  Skipping first semester filtering due to missing column")
                        else:
                            print(f"         🔍 DEBUG: Sample semester values: {program_data[semester_col_name].head(3).tolist()}")
                            program_data = program_data[~program_data[semester_col_name].apply(is_first_semester)]
                            print(f"         📊 After first semester exclusion: {len(program_data)} students (removed {before_first_sem_filter - len(program_data)})")
                        
                        if len(program_data) == 0:
                            print(f"         ❌ No students remaining after filters (but class size was adequate)")
                            continue
                        
                        # Use existing DIFFERENCE column
                        program_data = program_data.copy()
                        program_data['improvement'] = program_data[required_cols['difference']].apply(clean_numeric_value).round(3) 
                        
                        print(f"         📈 GPA Improvements from data:")
                        print(f"             Min improvement: {program_data['improvement'].min():.2f}")
                        print(f"             Max improvement: {program_data['improvement'].max():.2f}")
                        print(f"             Mean improvement: {program_data['improvement'].mean():.2f}")
                        
                        # OFFICIAL REQUIREMENT: Minimum improvement of 0.5 GPA
                        eligible_data = program_data[program_data['improvement'] >= 0.5]
                        print(f"             Students with >= 0.5 improvement: {len(eligible_data)}")
                        
                        if len(eligible_data) > 0:
                            print(f"         📋 Eligible students and their improvements:")
                            for _, student in eligible_data.iterrows():
                                student_name = student.get(required_cols['name'], 'Unknown')
                                improvement = student.get('improvement', 0)
                                print(f"             • {student_name}: {improvement:.2f}")
                        
                        if not eligible_data.empty:
                            # OFFICIAL RULE: Find highest improvement and award to ALL with that improvement (no tie-breaking)
                            max_improvement = eligible_data['improvement'].max()
                            program_data = eligible_data[eligible_data['improvement'] == max_improvement]
                            program_data = program_data.sort_values([required_cols['name']], ascending=[True])
                            print(f"         ✨ TAI AWARDED: Top improvement {max_improvement:.2f} - {len(program_data)} student(s) receive prize")
                            print(f"         📋 Winners:")
                            for _, winner in program_data.iterrows():
                                winner_name = winner.get(required_cols['name'], 'Unknown')
                                print(f"             🏆 {winner_name}: {max_improvement:.2f} improvement")
                            print(f"         📋 Note: Class had {total_class_size} total students (meets minimum requirement)")
                        else:
                            program_data = pd.DataFrame()
                            print(f"         ❌ No students meet 0.5+ improvement criteria (but class size was adequate)")
                    
                    elif report_type == "TAP":
                        print(f"         🔍 Starting TAP analysis for {len(program_data)} students")
                        
                        # OFFICIAL REQUIREMENT: Check minimum class size FIRST (before any filtering)
                        total_class_size = len(program_data)
                        if total_class_size < 2:
                            print(f"         ❌ Class size: {total_class_size} students - Official requirement: minimum 2 students in class")
                            continue
                        else:
                            print(f"         ✅ Class size: {total_class_size} students - Meets minimum requirement")
                        
                        # Remove students with missing GPA
                        program_data = program_data.dropna(subset=[required_cols['current_gpa']])
                        print(f"         📊 After removing missing GPA: {len(program_data)} students")
                        
                        # Remove failed students (TAP is based on current GPA only - a prior
                        # semester fail must not disqualify a student who tops the current GPA)
                        before_fail_filter = len(program_data)
                        program_data = program_data[~program_data.apply(lambda row: is_failed_student(row, required_cols, check_previous_gpa=False), axis=1)]
                        print(f"         📊 After removing failed students: {len(program_data)} students (removed {before_fail_filter - len(program_data)})")

                        if len(program_data) == 0:
                            print(f"         ❌ No students remaining after filters (but class size was adequate)")
                            continue
                        
                        # Clean numeric values
                        program_data = program_data.copy()
                        program_data['current_gpa_clean'] = program_data[required_cols['current_gpa']].apply(clean_numeric_value)
                        
                        print(f"         📈 GPA Analysis:")
                        print(f"             Min GPA: {program_data['current_gpa_clean'].min():.1f}")
                        print(f"             Max GPA: {program_data['current_gpa_clean'].max():.1f}")
                        
                        # OFFICIAL REQUIREMENT: Minimum GPA of 6.0 (A Grade)
                        eligible_data = program_data[program_data['current_gpa_clean'] >= 6.0]
                        print(f"             Students with >= 6.0 GPA (A Grade): {len(eligible_data)}")
                        
                        if not eligible_data.empty:
                            # Find highest GPA
                            max_gpa = eligible_data['current_gpa_clean'].max()
                            top_gpa_students = eligible_data[eligible_data['current_gpa_clean'] == max_gpa]

                            # OFFICIAL RULE: Use weighted average combined percentage for tie-breaking.
                            # Students who share the top GPA but lose the weighted-average tie-break
                            # are still shown (greyed out) rather than dropped, so the reader can see
                            # who was in contention for the award.
                            if len(top_gpa_students) > 1:
                                print(f"         🔄 Tie-breaking required: {len(top_gpa_students)} students with GPA {max_gpa:.1f}")
                                top_gpa_students = top_gpa_students.copy()
                                top_gpa_students['weighted_avg_clean'] = top_gpa_students[required_cols['weighted_average']].apply(clean_numeric_value)
                                max_weighted_avg = top_gpa_students['weighted_avg_clean'].max()
                                top_gpa_students['is_greyed'] = top_gpa_students['weighted_avg_clean'] != max_weighted_avg

                                winners = top_gpa_students[~top_gpa_students['is_greyed']].sort_values([required_cols['name']], ascending=[True])
                                tied_others = top_gpa_students[top_gpa_students['is_greyed']].sort_values([required_cols['name']], ascending=[True])
                                program_data = pd.concat([winners, tied_others])
                                print(f"         ✨ TAP AWARDED: GPA {max_gpa:.1f}, Weighted Avg {max_weighted_avg:.2f} - {len(winners)} student(s) receive prize, {len(tied_others)} shown greyed (same GPA, lower weighted avg)")
                            else:
                                program_data = top_gpa_students.sort_values([required_cols['name']], ascending=[True]).copy()
                                program_data['is_greyed'] = False
                                print(f"         ✨ TAP AWARDED: GPA {max_gpa:.1f} - {len(program_data)} student(s) receive prize")
                            print(f"         📋 Note: Class had {total_class_size} total students (meets minimum requirement)")
                        else:
                            program_data = pd.DataFrame()
                            print(f"         ❌ No students meet 6.0+ GPA criteria (but class size was adequate)")
                    
                    # Add program data to table
                    if not program_data.empty:
                        # Add program header
                        program_row = table.add_row()
                        program_row.cells[0].text = program
                        
                        # Merge cells based on report type - FIXED FOR ALL TYPES
                        if report_type == "TAI":
                            program_row.cells[0].merge(program_row.cells[6])  # TAI has 7 columns
                        else:  # TAP or CTAP (though CTAP doesn't use program rows)
                            program_row.cells[0].merge(program_row.cells[5])  # TAP has 6 columns
                        
                        para = program_row.cells[0].paragraphs[0]
                        run = para.runs[0]
                        run.bold = True
                        run.font.name = 'Times New Roman'
                        run.font.size = Pt(12)
                        para.alignment = WD_ALIGN_PARAGRAPH.LEFT
                        
                        # Add student data
                        for _, student in program_data.iterrows():
                            row_cells = table.add_row().cells
                            is_greyed_row = bool(student.get('is_greyed', False))

                            row_cells[0].text = str(sl_no_counter)
                            row_cells[1].text = str(student.get(required_cols.get('regd_no', ''), 'N/A'))
                            row_cells[2].text = str(student.get(required_cols.get('name', ''), 'N/A'))

                            if report_type == "TAI":
                                row_cells[3].text = f"{student.get('current_gpa_clean', clean_numeric_value(student.get(required_cols['current_gpa'], 0))):.1f}"
                                row_cells[4].text = f"{clean_numeric_value(student.get(required_cols['previous_gpa'], 0)):.1f}"
                                row_cells[5].text = f"{student.get('improvement', 0):.1f}"
                                row_cells[6].text = str(student.get(required_cols.get('semester', ''), 'N/A'))
                            else:  # TAP or CTAP (same format)
                                row_cells[3].text = f"{student.get('current_gpa_clean', clean_numeric_value(student.get(required_cols['current_gpa'], 0))):.1f}"
                                row_cells[4].text = str(student.get(required_cols.get('letter_grade', ''), 'N/A'))
                                row_cells[5].text = str(student.get(required_cols.get('semester', ''), 'N/A'))

                            # Format cells
                            for idx, cell in enumerate(row_cells):
                                alignment = WD_ALIGN_PARAGRAPH.LEFT if idx == 2 else WD_ALIGN_PARAGRAPH.CENTER
                                cell.paragraphs[0].alignment = alignment
                                run = cell.paragraphs[0].runs[0]
                                run.font.size = Pt(12)
                                run.font.name = 'Times New Roman'
                                if is_greyed_row:
                                    run.font.color.rgb = RGBColor(0x80, 0x80, 0x80)

                            sl_no_counter += 1
                    else:
                        print(f"         ⚠️ No students qualify for {program} - skipping program section")
        
        # END OF ALL DATA PROCESSING - Exit loop and finalize document
        print(f"\n🔚 All valid semesters processed. Finalizing document...")
        # End of semester processing - all data has been processed
        print(f"\n✅ Data processing complete!")
        print(f"📊 Processed {len(valid_semesters)} semesters with content")
        print(f"👥 Added {total_students_added} students to the report")
        
        # Save document immediately after data processing - no additional content
        print(f"\n💾 Saving document to: {save_path}")
        doc.save(save_path)
        
        total_students_processed = sl_no_counter - 1
        print(f"\n🎉 Document Generation Complete!")
        print(f"📊 Summary Statistics:")
        print(f"   • Report Type: {report_type}")
        print(f"   • Total Students Processed: {total_students_processed}")
        print(f"   • Semesters Included: {len(valid_semesters)}")
        print(f"   • Programs Analyzed: {len(programs)}")
        print(f"   • Document Saved: {os.path.basename(save_path)}")
        
        if total_students_processed == 0:
            print(f"⚠️  WARNING: No students found meeting {report_type} criteria!")
            print(f"   Check if your data has the required columns and meets minimum thresholds.")
        
        return save_path
        
    except Exception as e:
        print(f"❌ Error in populate_doc_template: {str(e)}")
        print(f"📍 Error details:")
        print(f"   Excel file: {excel_file}")
        print(f"   Report type: {report_type}")
        print(f"   Available columns: {list(df.columns) if 'df' in locals() else 'Not loaded'}")
        print(f"   Required columns mapping: {required_cols if 'required_cols' in locals() else 'Not created'}")
        
        import traceback
        traceback.print_exc()
        raise Exception(f"Error generating document: {str(e)}")
    

def generate_no_tai_programs_report(excel_file, year, semester, month, campus, programs, save_path):
    """Generate a report showing programs/degrees that received NO TAI awards (0 students with ≥0.5 improvement)"""
    try:
        print(f"📊 Generating NO TAI Programs Report...")
        
        # Load Excel data
        df = pd.read_excel(excel_file)
        df.columns = [str(col) for col in df.columns]
        
        # Column mapping (same as your existing code)
        required_cols = {
            'program': 'Program',
            'campus': 'Campus', 
            'semester': 'Semester',
            'regd_no': 'Regd No',
            'name': 'Name',
            'current_gpa': 'CURRENT_GPA',
            'previous_gpa': 'PREVIOUS_GPA',
            'difference': 'DIFFERENCE'
        }
        
        # Create Word document with same formatting as other reports
        doc = Document()
        
        # Add same header formatting as your other reports
        section = doc.sections[0]
        section.top_margin = Cm(1.27)
        section.bottom_margin = Cm(1)
        section.left_margin = Cm(1)
        section.right_margin = Cm(1)
        
        # Title Section
        title = doc.add_paragraph()
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = title.add_run("Sri Sathya Sai Institute of Higher Learning")
        run.bold = True
        run.font.size = Pt(20)
        run.font.name = 'Times New Roman'
        
        subtitle = doc.add_paragraph()
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = subtitle.add_run("(Deemed to be University)")
        run.bold = True
        run.font.size = Pt(15)
        run.font.name = 'Times New Roman'
        
        address = doc.add_paragraph()
        address.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = address.add_run("Vidyagiri, Prasanthi Nilayam-515134")
        run.bold = True
        run.font.size = Pt(14)
        run.font.name = 'Times New Roman'
        
        report_title = doc.add_paragraph()
        report_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = report_title.add_run("PROGRAMS WITH NO TAI AWARDS \n MISSING TAI ANALYSIS REPORT")
        run.bold = True
        run.font.size = Pt(16)
        run.font.name = 'Times New Roman'
        
        # Grey Strip Section
        grey_section = doc.add_paragraph()
        grey_section_format = grey_section.paragraph_format
        grey_section_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        shading_element = OxmlElement("w:shd")
        shading_element.set(qn("w:val"), "clear")
        shading_element.set(qn("w:color"), "auto")
        shading_element.set(qn("w:fill"), "D9D9D9")
        grey_section._element.get_or_add_pPr().append(shading_element)
        
        run_left = grey_section.add_run(f"{month} {year} Examinations")
        run_left.font.size = Pt(14)
        run_left.font.name = 'Times New Roman'
        run_left.bold = True
        
        # Add campus text if specific campus selected
        if campus.upper() != "ALL CAMPUSES":
            run_right = grey_section.add_run(f"\t{campus} Campus")
            run_right.font.size = Pt(14)
            run_right.font.name = 'Times New Roman'
            run_right.bold = True
        
        # Create table with 4 columns as requested
        table = doc.add_table(rows=1, cols=4)
        table.style = 'Table Grid'
        table.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        # Headers as requested
        headers = ['Sl. No.', 'Degree', 'Awarded for the Semester', 'Reason']
        hdr_cells = table.rows[0].cells
        for i, header in enumerate(headers):
            hdr_cells[i].text = header
            hdr_cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = hdr_cells[i].paragraphs[0].runs[0]
            run.bold = True
            run.font.name = 'Times New Roman'
            run.font.size = Pt(11)
            
            # Add cell shading for header
            tc_pr = hdr_cells[i]._element.get_or_add_tcPr()
            cell_shading = OxmlElement("w:shd")
            cell_shading.set(qn("w:val"), "clear")
            cell_shading.set(qn("w:fill"), "BFBFBF")
            tc_pr.append(cell_shading)
        
        # Filter data
        filtered_df = df.copy()
        
        # Filter by campus if specified
        if campus.upper() != "ALL CAMPUSES":
            filtered_df = filtered_df[filtered_df[required_cols['campus']].str.upper() == campus.upper()]
        
        # Parse semesters
        semester_list = [s.strip() for s in semester.split(',')]
        
        # Serial number counter
        sl_no = 1
        
        # Process each semester
        for current_semester in semester_list:
            current_semester = current_semester.upper()
            
            # Filter data for current semester
            semester_data = filtered_df[filtered_df[required_cols['semester']].str.upper() == current_semester]
            
            if len(semester_data) == 0:
                continue
            
            # Get unique programs for this semester
            unique_programs = sorted(semester_data[required_cols['program']].dropna().unique())
            
            print(f"\n📅 Analyzing Semester: {current_semester}")
            
            for program in unique_programs:
                print(f"   📖 Analyzing program: {program}")
                
                # Filter data for current program
                program_data = semester_data[semester_data[required_cols['program']].str.upper() == program.upper()]
                
                if len(program_data) == 0:
                    continue
                
                # Apply TAI analysis to check if this program has 0 students with TAI
                reason = None
                total_students = len(program_data)
                
                if total_students < 2:
                    reason = f"Insufficient class size ({total_students} student{'s' if total_students != 1 else ''})"
                else:
                    # Remove students with missing GPA data
                    required_gpa_cols = [required_cols['current_gpa'], required_cols['previous_gpa'], required_cols['difference']]
                    valid_data = program_data.dropna(subset=required_gpa_cols)
                    
                    if len(valid_data) == 0:
                        reason = "No students with complete GPA data"
                    else:
                        # Remove failed students
                        passed_data = valid_data[~valid_data.apply(lambda row: is_failed_student(row, required_cols), axis=1)]
                        
                        if len(passed_data) == 0:
                            reason = "All students have failed grades"
                        else:
                            # Remove first semester students (TAI not applicable)
                            non_first_sem = passed_data[~passed_data[required_cols['semester']].apply(is_first_semester)]
                            
                            if len(non_first_sem) == 0:
                                reason = "All students are first semester (TAI not applicable)"
                            else:
                                # Check for improvements ≥ 0.5
                                non_first_sem = non_first_sem.copy()
                                non_first_sem['improvement'] = non_first_sem[required_cols['difference']].apply(clean_numeric_value)
                                eligible_students = non_first_sem[non_first_sem['improvement'] >= 0.5]
                                
                                if len(eligible_students) == 0:
                                    # This is what we want to report - 0 students with ≥0.5 improvement
                                    max_improvement = non_first_sem['improvement'].max() if len(non_first_sem) > 0 else 0
                                    reason = f"0 students achieved ≥0.5 GPA improvement (highest: {max_improvement:.2f})"
                                else:
                                    # This program has TAI winners, skip it
                                    print(f"      ✅ Program has {len(eligible_students)} TAI eligible students - skipping")
                                    continue
                
                # Add row for program with no TAI
                if reason:
                    row = table.add_row()
                    row.cells[0].text = str(sl_no)
                    row.cells[1].text = program  # Degree column
                    row.cells[2].text = current_semester  # Awarded for the Semester
                    row.cells[3].text = reason  # Reason
                    
                    # Format cells
                    for j, cell in enumerate(row.cells):
                        if j == 1 or j == 3:  # Left align Degree and Reason columns
                            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
                        else:  # Center align Sl. No. and Semester columns
                            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                        
                        run = cell.paragraphs[0].runs[0]
                        run.font.size = Pt(11)
                        run.font.name = 'Times New Roman'
                    
                    sl_no += 1
                    print(f"      ❌ NO TAI: {reason}")
        
        # Add summary paragraph
        summary = doc.add_paragraph()
        summary.add_run(f"\nTotal Programs/Degrees with No TAI Awards: {sl_no - 1}")
        summary_run = summary.runs[0]
        summary_run.font.size = Pt(12)
        summary_run.font.name = 'Times New Roman'
        summary_run.bold = True
        
        # Save document
        doc.save(save_path)
        print(f"✅ NO TAI Programs report saved: {save_path}")
        print(f"📊 Total programs with no TAI: {sl_no - 1}")
        
        return save_path
        
    except Exception as e:
        print(f"❌ Error generating NO TAI report: {str(e)}")
        import traceback
        traceback.print_exc()
        raise

class ModernAcademicReportGenerator:
    def __init__(self, root):
        self.root = root
        self.root.title("SSSIHL Academic Report Generator Pro")
        self.root.geometry("1000x750")
        
        # Load and save theme settings first
        self.config_file = os.path.join(os.path.expanduser("~"), "report_generator_config.json")
        self.settings = self.load_settings()
        
        # Initialize recent_files before it's used
        self.recent_files = self.settings.get("recent_files", [])
        
        # Store original functions from imported module
        self.populate_doc_template = populate_doc_template
        self.create_document_path = create_document_path
        
        # Set theme colors - modern dark theme
        self.theme = self.settings.get("theme", "dark")
        self.set_theme(self.theme)
        
        # Initialize icon cache
        self.icons = {}
        
        # Variables
        self.excel_path = tk.StringVar()
        self.year = tk.StringVar(value=str(datetime.now().year))
        self.month = tk.StringVar(value=datetime.now().strftime("%B"))
        self.campus_var = tk.StringVar()
        self.report_type = tk.StringVar(value="TAI")  # Default to TAI
        self.semester_vars = {}  # Will hold variables for semester checkboxes
        
        # Configure ttk styles
        self.configure_styles()
        
        # Main container with padding
        self.main_container = ttk.Frame(root, style='MainContainer.TFrame')
        self.main_container.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)
        
        # Create header with app title and theme toggle
        self.create_header()
        
        # Create modern tab-based interface
        self.notebook = ttk.Notebook(self.main_container)
        self.notebook.pack(fill=tk.BOTH, expand=True, pady=10)
        
        # Create tabs
        self.setup_tab = ttk.Frame(self.notebook, style='Tab.TFrame')
        self.data_tab = ttk.Frame(self.notebook, style='Tab.TFrame')
        self.console_tab = ttk.Frame(self.notebook, style='Tab.TFrame')
        
        self.notebook.add(self.setup_tab, text="  📊 Setup & Configure  ")
        self.notebook.add(self.data_tab, text="  📋 Data Preview  ")
        self.notebook.add(self.console_tab, text="  💻 Console Output  ")
        
        # Setup Tab Content
        self.create_setup_tab()
        
        # Data Preview Tab Content
        self.create_data_preview_tab()
        
        # Console Tab Content
        self.create_console_tab()
        
        # Status bar
        self.create_status_bar()
        
        # Redirect print statements to the console
        self.redirect = RedirectText(self.console)
        sys.stdout = self.redirect
        
        # Bind event for tab change
        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab_change)
        
        # Recent files tracking
        self.recent_files = self.settings.get("recent_files", [])
        
    def load_settings(self):
        """Load settings from config file"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except:
                return {"theme": "dark", "recent_files": []}
        return {"theme": "dark", "recent_files": []}
    
    def save_settings(self):
        """Save settings to config file"""
        try:
            with open(self.config_file, 'w') as f:
                json.dump(self.settings, f)
        except:
            pass
    
    def set_theme(self, theme):
        """Set theme colors based on theme name"""
        self.theme = theme
        
        if theme == "dark":
            # Dark theme
            self.bg_color = "#1e1e2e"  # Dark background
            self.card_bg = "#282838"   # Slightly lighter for cards
            self.accent_color = "#7dcfff"  # Cyan-blue accent
            self.accent_dark = "#5cacde"  # Darker accent for buttons
            self.text_color = "#d9e0ee"  # Light gray text
            self.heading_color = "#b4befe"  # Light purple for headings
            self.success_color = "#abe9b3"  # Pastel green
            self.warning_color = "#fae3b0"  # Pastel yellow
            self.error_color = "#f28fad"    # Pastel red
            self.border_color = "#313244"   # Border color
            self.hover_color = "#313244"    # Hover color
        else:
            # Light theme
            self.bg_color = "#f5f5fa"  # Light background
            self.card_bg = "#ffffff"   # White for cards
            self.accent_color = "#5baddf"  # Blue accent
            self.accent_dark = "#4a99d0"  # Darker accent for buttons
            self.text_color = "#2c3e50"  # Dark blue-gray text
            self.heading_color = "#1b4d89"  # Darker blue for headings
            self.success_color = "#4caf50"  # Green
            self.warning_color = "#ff9800"  # Orange
            self.error_color = "#f44336"    # Red
            self.border_color = "#e0e0e6"   # Border color
            self.hover_color = "#e9e9ef"    # Hover color
        
        # Update settings
        self.settings["theme"] = theme
        self.save_settings()
        
    def configure_styles(self):
        """Configure ttk styles for modern look"""
        style = ttk.Style()
        
        # Configure frame styles
        style.configure('MainContainer.TFrame', background=self.bg_color)
        style.configure('Tab.TFrame', background=self.bg_color)
        style.configure('Card.TFrame', background=self.card_bg)
        
        # Configure label styles
        style.configure('TLabel', background=self.bg_color, foreground=self.text_color, font=('Segoe UI', 10))
        style.configure('Card.TLabel', background=self.card_bg, foreground=self.text_color, font=('Segoe UI', 10))
        style.configure('Header.TLabel', font=('Segoe UI', 12, 'bold'), foreground=self.heading_color, background=self.bg_color)
        style.configure('Title.TLabel', font=('Segoe UI', 16, 'bold'), foreground=self.heading_color, background=self.bg_color)
        style.configure('CardTitle.TLabel', font=('Segoe UI', 12, 'bold'), foreground=self.heading_color, background=self.card_bg)
        
        # Configure button styles
        style.configure('TButton', font=('Segoe UI', 10))
        style.configure('Accent.TButton', font=('Segoe UI', 10, 'bold'))
        style.map('Accent.TButton', 
                 background=[('active', self.accent_dark), ('!disabled', self.accent_color)],
                 foreground=[('active', 'white'), ('!disabled', 'white')])
        
        # Configure entry and combobox styles
        style.configure('TEntry', font=('Segoe UI', 10))
        style.configure('TCombobox', font=('Segoe UI', 10))
        
        # Configure checkbox and radiobutton styles
        style.configure('TRadiobutton', background=self.card_bg, foreground=self.text_color, font=('Segoe UI', 10))
        style.configure('TCheckbutton', background=self.card_bg, foreground=self.text_color, font=('Segoe UI', 10))
        
        # Configure notebook styles
        style.configure('TNotebook', background=self.bg_color, borderwidth=0)
        style.configure('TNotebook.Tab', font=('Segoe UI', 10, 'bold'), padding=[15, 5])
        style.map('TNotebook.Tab', background=[('selected', self.card_bg), ('!selected', self.bg_color)],
                 foreground=[('selected', self.heading_color), ('!selected', self.text_color)])
        
        # Configure scrollbar styles
        style.configure('TScrollbar', background=self.card_bg, borderwidth=0, arrowsize=14)
        style.map('TScrollbar', background=[('active', self.hover_color)])
        
        # Configure separator styles
        style.configure('TSeparator', background=self.border_color)
    
    def create_header(self):
        """Create the app header with logo and controls"""
        header_frame = ttk.Frame(self.main_container, style='MainContainer.TFrame')
        header_frame.pack(fill=tk.X, pady=(0, 15))
        
        # App Title with 'Tech' styling
        title_label = ttk.Label(header_frame, text="SSSIHL Academic Report", style='Title.TLabel')
        title_label.pack(side=tk.LEFT)
        
        generator_label = ttk.Label(header_frame, text="Generator Pro", style='Title.TLabel')
        generator_label.configure(foreground=self.accent_color)
        generator_label.pack(side=tk.LEFT, padx=(0, 5))
        
        # Version info
        version_label = ttk.Label(header_frame, text="v3.1-NoBlankPages", foreground=self.accent_color, 
                                background=self.bg_color, font=('Segoe UI', 9))
        version_label.pack(side=tk.LEFT, padx=(0, 10))
        
        # Theme toggle button
        theme_text = "☀️" if self.theme == "dark" else "🌙"
        theme_btn = ttk.Button(header_frame, text=theme_text, width=3,
                             command=self.toggle_theme)
        theme_btn.pack(side=tk.RIGHT)
    
    def toggle_theme(self):
        """Toggle between light and dark themes"""
        new_theme = "light" if self.theme == "dark" else "dark"
        self.set_theme(new_theme)
        
        # Reconfigure styles with new theme colors
        self.configure_styles()
        
        # Recreate UI with new theme
        self.main_container.destroy()
        self.main_container = ttk.Frame(self.root, style='MainContainer.TFrame')
        self.main_container.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)
        
        # Recreate all UI elements
        self.create_header()
        
        # Create modern tab-based interface
        self.notebook = ttk.Notebook(self.main_container)
        self.notebook.pack(fill=tk.BOTH, expand=True, pady=10)
        
        # Create tabs
        self.setup_tab = ttk.Frame(self.notebook, style='Tab.TFrame')
        self.data_tab = ttk.Frame(self.notebook, style='Tab.TFrame')
        self.console_tab = ttk.Frame(self.notebook, style='Tab.TFrame')
        
        self.notebook.add(self.setup_tab, text="  📊 Setup & Configure  ")
        self.notebook.add(self.data_tab, text="  📋 Data Preview  ")
        self.notebook.add(self.console_tab, text="  💻 Console Output  ")
        
        # Recreate tab contents
        self.create_setup_tab()
        self.create_data_preview_tab()
        self.create_console_tab()
        
        # Recreate status bar
        self.create_status_bar()
        
        # Update redirects
        self.redirect = RedirectText(self.console)
        sys.stdout = self.redirect
        
        # Rebind events
        self.notebook.bind("<<NotebookTabChanged>>", self.on_tab_change)
    
    def create_card(self, parent, title):
        """Create a card-like container with title"""
        card = ttk.Frame(parent, style='Card.TFrame')
        card.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Add a subtle border
        card.configure(borderwidth=1, relief="solid")
        
        # Title with line underneath
        title_frame = ttk.Frame(card, style='Card.TFrame')
        title_frame.pack(fill=tk.X, padx=15, pady=(15, 5))
        
        title_label = ttk.Label(title_frame, text=title, style='CardTitle.TLabel')
        title_label.pack(side=tk.LEFT, anchor=tk.W)
        
        separator = ttk.Separator(card, orient='horizontal')
        separator.pack(fill=tk.X, padx=15, pady=(0, 10))
        
        # Content container
        content = ttk.Frame(card, style='Card.TFrame')
        content.pack(fill=tk.BOTH, expand=True, padx=15, pady=(0, 15))
        
        return content
    
    def create_setup_tab(self):
        """Create contents for the setup tab"""
        # Setup tab has two columns
        left_frame = ttk.Frame(self.setup_tab, style='Tab.TFrame')
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        right_frame = ttk.Frame(self.setup_tab, style='Tab.TFrame')
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(10, 0))
        
        # Left column - file selection, report settings, semester selection
        file_content = self.create_card(left_frame, "📁 Excel File Selection")
        self.create_file_selection(file_content)
        
        settings_content = self.create_card(left_frame, "⚙️ Report Configuration")
        self.create_report_settings(settings_content)
        
        semester_content = self.create_card(left_frame, "📅 Semester Selection")
        self.create_semester_selection(semester_content)
        
        # Right column - report criteria, action buttons
        criteria_content = self.create_card(right_frame, "📋 Report Criteria Guide")
        self.create_report_criteria(criteria_content)
        
        # Generate button card
        generate_content = self.create_card(right_frame, "🚀 Document Generation")
        self.create_generate_section(generate_content)
    
    def create_file_selection(self, parent):
        """Create file selection controls"""
        frame = ttk.Frame(parent, style='Card.TFrame')
        frame.pack(fill=tk.X, pady=5)
        
        ttk.Label(frame, text="Excel File:", style='Card.TLabel').grid(row=0, column=0, sticky=tk.W, pady=5)
        
        entry_frame = ttk.Frame(frame, style='Card.TFrame')
        entry_frame.grid(row=0, column=1, sticky=tk.W+tk.E, pady=5, padx=5)
        entry_frame.columnconfigure(0, weight=1)
        
        file_entry = ttk.Entry(entry_frame, textvariable=self.excel_path, width=40)
        file_entry.grid(row=0, column=0, sticky=tk.W+tk.E)
        
        browse_btn = ttk.Button(entry_frame, text="📂 Browse Files", command=self.browse_excel, style='Accent.TButton')
        browse_btn.grid(row=0, column=1, padx=(5, 0))
        
        # Configure grid weights
        frame.columnconfigure(1, weight=1)
        
        # Recent files section
        if self.recent_files:
            recent_frame = ttk.Frame(parent, style='Card.TFrame')
            recent_frame.pack(fill=tk.X, pady=(10, 5))
            
            ttk.Label(recent_frame, text="📁 Recent Files:", style='Card.TLabel').pack(anchor=tk.W, pady=(0, 5))
            
            for i, file_path in enumerate(self.recent_files[-5:]):  # Show last 5 files
                if i >= 5:  # Limit to 5 recent files
                    break
                    
                file_btn = ttk.Button(
                    recent_frame, 
                    text=f"📄 {os.path.basename(file_path)}",
                    command=lambda f=file_path: self.load_recent_file(f)
                )
                file_btn.pack(fill=tk.X, pady=2)
    
    def load_recent_file(self, file_path):
        """Load a recent file"""
        if os.path.exists(file_path):
            self.excel_path.set(file_path)
            self.load_excel_file(file_path)
        else:
            messagebox.showerror("Error", f"File not found: {file_path}")
            # Remove from recent files
            if file_path in self.recent_files:
                self.recent_files.remove(file_path)
                self.settings["recent_files"] = self.recent_files
                self.save_settings()
    
    def create_report_settings(self, parent):
        """Create report settings controls"""
        # Use grid layout for form
        for i in range(2):  # Configure grid columns
            parent.columnconfigure(i, weight=1)
        
        # Add fields with modern look
        ttk.Label(parent, text="Academic Year:", style='Card.TLabel').grid(row=0, column=0, sticky=tk.W, pady=10)
        ttk.Entry(parent, textvariable=self.year, width=20).grid(row=0, column=1, sticky=tk.W, pady=10, padx=5)
        
        ttk.Label(parent, text="Month:", style='Card.TLabel').grid(row=1, column=0, sticky=tk.W, pady=10)
        months = ['January', 'February', 'March', 'April', 'May', 'June', 
                 'July', 'August', 'September', 'October', 'November', 'December']
        month_combo = ttk.Combobox(parent, textvariable=self.month, values=months, width=20)
        month_combo.grid(row=1, column=1, sticky=tk.W, pady=10, padx=5)
        
        ttk.Label(parent, text="Campus:", style='Card.TLabel').grid(row=2, column=0, sticky=tk.W, pady=10)
        self.campus_combo = ttk.Combobox(parent, textvariable=self.campus_var, width=20)
        self.campus_combo.grid(row=2, column=1, sticky=tk.W, pady=10, padx=5)
        
        # Report Type selection - use modern radio buttons
        ttk.Label(parent, text="Report Type:", style='Card.TLabel').grid(row=3, column=0, sticky=tk.W+tk.N, pady=10)
        
        report_frame = ttk.Frame(parent, style='Card.TFrame')
        report_frame.grid(row=3, column=1, sticky=tk.W, pady=10)
        
        # Create more visually appealing radio options
        for i, (value, text) in enumerate([
            ("TAI", "🏆 Top Academic Improvement (TAI)"),
            ("TAP", "🥇 Top Academic Performance (TAP)"),
            ("CTAP", "🎯 Campus Top Performance (CTAP)"),
            ("NO_TAI", "❌ Programs with No TAI Awards")
        ]):
            rb = ttk.Radiobutton(
                report_frame, text=text, variable=self.report_type, value=value
            )
            rb.pack(anchor=tk.W, pady=5)
    
    def create_semester_selection(self, parent):
        """Create semester selection area with checkboxes"""
        ttk.Label(parent, text="Select semesters to include:", style='Card.TLabel').pack(anchor=tk.W, pady=(0, 10))
        
        # Create container for checkboxes with scrolling if needed
        self.checkbox_container = ttk.Frame(parent, style='Card.TFrame')
        self.checkbox_container.pack(fill=tk.BOTH, expand=True)
        
        # This will be populated when an Excel file is loaded
        self.checkbox_frame = ttk.Frame(self.checkbox_container, style='Card.TFrame')
        self.checkbox_frame.pack(fill=tk.BOTH, expand=True)
        
        # Add select all/none controls
        control_frame = ttk.Frame(parent, style='Card.TFrame')
        control_frame.pack(fill=tk.X, pady=(10, 0))
        
        select_all_btn = ttk.Button(control_frame, text="✅ Select All", 
                                  command=lambda: self.select_all_semesters(True))
        select_all_btn.pack(side=tk.LEFT, padx=(0, 5))
        
        select_none_btn = ttk.Button(control_frame, text="❌ Clear All", 
                                   command=lambda: self.select_all_semesters(False))
        select_none_btn.pack(side=tk.LEFT)
    
    def select_all_semesters(self, select):
        """Select all or none of the semester checkboxes"""
        for var in self.semester_vars.values():
            var.set(select)
    
    def create_report_criteria(self, parent):
        """Create the report criteria information area"""
        criteria_text = ScrolledText(parent, height=16, width=40, wrap=tk.WORD,
                                  font=('Segoe UI', 10))
        criteria_text.pack(fill=tk.BOTH, expand=True)
        
        # Configure colors for the dark theme
        criteria_text.configure(background=self.card_bg, foreground=self.text_color,
                              insertbackground=self.text_color, selectbackground=self.accent_color,
                              selectforeground="white")
        
        info_text = """📋 Official SSSIHL Academic Excellence Criteria (July 2024):

🏆 TAI (Top Academic Improvement Prize):
• OFFICIAL RULE: Given to student with HIGHEST difference between current and previous semester GPA
• MINIMUM: 0.5 GPA improvement required
• MINIMUM: 2 students per class/programme required
• EXCLUSIONS: Not applicable to first semester students of UG/PG/Professional programmes
• TIE-BREAKING: ALL students with same highest improvement get the prize (no tie-breaking)
• ELIGIBILITY: Students with "Fail" grades are excluded
• Table Format: Sl. No. | Regd. No. | Name | Current GPA | Previous GPA | Impr. | Current Semester

🥇 TAP (Top Academic Performance Prize):
• OFFICIAL RULE: Given to student with HIGHEST GPA in each academic programme
• MINIMUM: GPA of 6.0 (A Grade) required for eligibility
• MINIMUM: 2 students per class/programme required
• TIE-BREAKING: Uses weighted average combined percentage when multiple students have same GPA
• ELIGIBILITY: Students with "Fail" grades are excluded
• Table Format: Sl.No. | Regd.No. | Name | Highest GPA | Current Semester

🎯 CTAP (Campus Top Academic Performance Prize):
• OFFICIAL RULE: Given to student with HIGHEST GPA across entire campus (all programmes)
• MINIMUM: GPA of 6.0 (A Grade) required for eligibility
• TIE-BREAKING: Uses weighted average combined percentage when multiple students have same GPA
• SCOPE: Campus-wide comparison (not programme-wise)
• ELIGIBILITY: Students with "Fail" grades are excluded
• Table Format: Sl.No. | Regd.No. | Name | Highest GPA | Current Semester

📊 Weighted Average Combined Percentage Calculation:
1. Credit(s) of each paper × Combined percentage of marks in that paper
2. Sum across all papers of the semester
3. Divide by sum of credits of all papers in the semester

🚫 Exclusions (Official Requirements):
• Students with "Fail" grades in any subject
• Students with GPA below minimum thresholds
• First semester students (for TAI only)
• Classes with less than 2 students (for TAP/TAI)
• Students with missing or invalid GPA data

📄 Document Features:
• Official SSSIHL letterhead and formatting
• Page numbering and professional layout
• Semester-wise grouping with page breaks
• Programme-wise listing (TAI/TAP) or campus-wide (CTAP)
• Automatic sorting and proper formatting

⚠️ Critical Notes:
- These criteria are per official SSSIHL guidelines (July 2024)
- Awards recognize genuine academic excellence and improvement
- Minimum requirements ensure institutional academic standards
- Failed students are ineligible regardless of other criteria"""
        
        criteria_text.insert(tk.END, info_text)
        criteria_text.configure(state="disabled")
    
    def create_generate_section(self, parent):
        """Create the report generation section with buttons"""
        info_frame = ttk.Frame(parent, style='Card.TFrame')
        info_frame.pack(fill=tk.X, pady=(0, 15))
        
        # Preview of file information
        self.file_info = ScrolledText(info_frame, height=5, width=40, wrap=tk.WORD, 
                                    font=('Segoe UI', 10))
        self.file_info.pack(fill=tk.BOTH, expand=True)
        
        # Configure colors for the dark theme  
        self.file_info.configure(background=self.card_bg, foreground=self.text_color,
                               insertbackground=self.text_color, selectbackground=self.accent_color,
                               selectforeground="white")
        self.file_info.insert(tk.END, "📄 No file loaded.\n\nPlease select an Excel file to begin generating reports.")
        self.file_info.configure(state="disabled")
        
        # Action buttons
        button_frame = ttk.Frame(parent, style='Card.TFrame')
        button_frame.pack(fill=tk.X, pady=(5, 0))
        
        # Progress indicator (initially hidden)
        self.progress_var = tk.DoubleVar()
        self.progress = ttk.Progressbar(button_frame, orient="horizontal", 
                                      length=200, mode="determinate",
                                      variable=self.progress_var)
        self.progress.pack(side=tk.TOP, fill=tk.X, pady=(0, 10))
        self.progress.pack_forget()  # Hide initially
        
        # Buttons
        generate_btn = ttk.Button(button_frame, text="🚀 Generate SSSIHL Report", 
                               command=self.generate_report, style='Accent.TButton')
        generate_btn.pack(side=tk.LEFT, padx=(0, 5), pady=5)
        
        preview_btn = ttk.Button(button_frame, text="👁️ Preview Data", 
                              command=self.preview_data)
        preview_btn.pack(side=tk.LEFT, pady=5)
        
        exit_btn = ttk.Button(button_frame, text="🚪 Exit Application", 
                           command=self.root.destroy)
        exit_btn.pack(side=tk.RIGHT, pady=5)
    
    def create_data_preview_tab(self):
        """Create the data preview tab content"""
        # Create a container for the data preview
        preview_frame = ttk.Frame(self.data_tab, style='Tab.TFrame')
        preview_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Controls for filtering data
        filter_frame = ttk.Frame(preview_frame, style='Tab.TFrame')
        filter_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(filter_frame, text="Filter by:", style='TLabel').pack(side=tk.LEFT, padx=(0, 5))
        
        self.filter_var = tk.StringVar(value="All")
        filter_combo = ttk.Combobox(filter_frame, textvariable=self.filter_var, 
                                  values=["All", "Program", "Campus", "Semester"],
                                  width=15)
        filter_combo.pack(side=tk.LEFT, padx=(0, 5))
        
        self.filter_value_var = tk.StringVar()
        self.filter_value_combo = ttk.Combobox(filter_frame, textvariable=self.filter_value_var, 
                                             width=20)
        self.filter_value_combo.pack(side=tk.LEFT, padx=(0, 5))
        
        apply_btn = ttk.Button(filter_frame, text="🔍 Apply Filter", 
                            command=self.apply_data_filter)
        apply_btn.pack(side=tk.LEFT)
        
        reset_btn = ttk.Button(filter_frame, text="🔄 Reset Filter", 
                             command=self.reset_data_filter)
        reset_btn.pack(side=tk.LEFT, padx=(5, 0))
        
        # Stats summary 
        stats_frame = ttk.Frame(preview_frame, style='Tab.TFrame')
        stats_frame.pack(fill=tk.X, pady=(0, 10))
        
        self.stats_label = ttk.Label(stats_frame, text="No data loaded", style='TLabel')
        self.stats_label.pack(side=tk.LEFT)
        
        # Create data preview with Treeview
        self.create_data_treeview(preview_frame)
        
        # Add filter listeners
        filter_combo.bind("<<ComboboxSelected>>", self.on_filter_change)
    
    def create_data_treeview(self, parent):
        """Create a Treeview widget for data preview"""
        # Frame with scrollbars
        tree_frame = ttk.Frame(parent, style='Tab.TFrame')
        tree_frame.pack(fill=tk.BOTH, expand=True)
        
        # Create vertical scrollbar
        vsb = ttk.Scrollbar(tree_frame, orient="vertical")
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Create horizontal scrollbar
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal")
        hsb.pack(side=tk.BOTTOM, fill=tk.X)
        
        # Create Treeview with both scrollbars
        self.tree = ttk.Treeview(tree_frame, columns=(), 
                               yscrollcommand=vsb.set,
                               xscrollcommand=hsb.set)
        
        # Configure the Treeview colors for the theme
        style = ttk.Style()
        style.configure("Treeview", 
                      background=self.card_bg,
                      foreground=self.text_color,
                      fieldbackground=self.card_bg,
                      borderwidth=0)
        style.configure("Treeview.Heading", 
                      font=('Segoe UI', 10, 'bold'),
                      background=self.bg_color, 
                      foreground=self.heading_color)
        style.map('Treeview', 
                background=[('selected', self.accent_color)],
                foreground=[('selected', 'white')])
        
        # Connect scrollbars to treeview
        vsb.configure(command=self.tree.yview)
        hsb.configure(command=self.tree.xview)
        
        # Pack the treeview
        self.tree.pack(fill=tk.BOTH, expand=True)
        
        # Configure headings (will be set when data is loaded)
        self.tree.heading("#0", text="Index")
        
        # No data message
        self.tree.insert("", "end", text="No Data", values=("Please load an Excel file to view data",))
    
    def create_console_tab(self):
        """Create the console output tab content"""
        console_frame = ttk.Frame(self.console_tab, style='Tab.TFrame')
        console_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Add controls for the console
        control_frame = ttk.Frame(console_frame, style='Tab.TFrame')
        control_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Button(control_frame, text="🗑️ Clear Console", 
                 command=self.clear_console).pack(side=tk.LEFT)
        
        ttk.Button(control_frame, text="💾 Save Log", 
                 command=self.save_console_log).pack(side=tk.LEFT, padx=(5, 0))
        
        # Create console with custom styling
        self.console = ScrolledText(console_frame, height=25, width=80, wrap=tk.WORD,
                                  font=('Consolas', 10))
        self.console.pack(fill=tk.BOTH, expand=True)
        
        # Configure colors for the dark theme
        self.console.configure(background=self.card_bg, foreground=self.text_color,
                            insertbackground=self.text_color, selectbackground=self.accent_color,
                            selectforeground="white")
        self.console.insert(tk.END, "🚀 SSSIHL Academic Report Generator Pro Console\n")
        self.console.insert(tk.END, "=" * 50 + "\n")
        self.console.insert(tk.END, "Console initialized. Ready for report generation.\n\n")
        self.console.configure(state="disabled")
    
    def create_status_bar(self):
        """Create a modern status bar with progress indicator"""
        status_frame = ttk.Frame(self.main_container, style='MainContainer.TFrame')
        status_frame.pack(fill=tk.X, pady=(10, 0))
        
        # Add subtle separator above status bar
        separator = ttk.Separator(status_frame, orient='horizontal')
        separator.pack(fill=tk.X, pady=(0, 5))
        
        # Status message
        self.status_var = tk.StringVar(value="Ready to generate SSSIHL academic reports. Select an Excel file to begin.")
        status_label = ttk.Label(status_frame, textvariable=self.status_var, 
                              font=('Segoe UI', 9), foreground=self.text_color)
        status_label.pack(side=tk.LEFT)
        
        # Version and credits on the right
        credits_label = ttk.Label(status_frame, text="© 2025 SSSIHL - Academic Report Generator Pro", 
                               font=('Segoe UI', 9), foreground=self.text_color)
        credits_label.pack(side=tk.RIGHT)
    
    def on_tab_change(self, event):
        """Handle tab change events"""
        # Get the selected tab
        selected_tab = self.notebook.select()
        tab_id = self.notebook.index(selected_tab)
        
        # Update based on which tab is selected
        if tab_id == 1:  # Data Preview tab
            self.refresh_data_preview()
    
    def browse_excel(self):
        """Browse for Excel file and load it"""
        filename = filedialog.askopenfilename(
            title="Select Excel File for SSSIHL Report Generation",
            filetypes=[("Excel files", "*.xlsx *.xls")]
        )
        if filename:
            self.excel_path.set(filename)
            self.load_excel_file(filename)
    
    def load_excel_file(self, filename):
        """Load the selected Excel file and update UI"""
        self._update_status("Loading Excel file...")
        self.show_progress()
        
        # Update progress in steps to provide visual feedback
        self.progress_var.set(10)
        self.root.update_idletasks()
        
        try:
            # Load Excel file
            df = pd.read_excel(filename)
            
            # Progress update
            self.progress_var.set(30)
            self.root.update_idletasks()
            
            # Convert any datetime column names to strings
            df.columns = [str(col) for col in df.columns]
            
            # Display info to console
            print(f"📊 Excel file loaded successfully: {os.path.basename(filename)}")
            print(f"📈 Total records: {len(df)}")
            print("📝 Columns found:")
            for i, col in enumerate(df.columns):
                print(f"   {i+1}. '{col}'")
            
            # Progress update
            self.progress_var.set(50)
            self.root.update_idletasks()
            
            # FIXED COLUMN MAPPING - Use exact column names
            required_cols = {
                'program': 'Program',
                'campus': 'Campus', 
                'semester': 'Semester',
                'regd_no': 'Regd No',
                'name': 'Name',
                'current_gpa': 'CURRENT_GPA',
                'previous_gpa': 'PREVIOUS_GPA',
                'difference': 'DIFFERENCE',
                'weighted_average': 'Weighted Average'
            }
            
            # Verify columns exist
            found_columns = {}
            missing_columns = []
            
            for key, expected_col in required_cols.items():
                if expected_col in df.columns:
                    found_columns[key] = expected_col
                    print(f"✅ Found column '{expected_col}' for {key}")
                else:
                    missing_columns.append(expected_col)
                    print(f"❌ Missing column '{expected_col}' for {key}")
            
            if missing_columns:
                self.hide_progress()
                messagebox.showerror("Error", f"Missing required columns: {missing_columns}")
                self._update_status("❌ Error: Missing required columns.")
                return
            
            print(f"🔍 All required columns found: {found_columns}")
            
            # Update progress
            self.progress_var.set(70)
            self.root.update_idletasks()
            
            # Store the DataFrame and column mappings
            self.current_df = df
            self.current_cols = found_columns
            
            # Get unique values for dropdowns
            unique_programs = sorted(df[required_cols['program']].dropna().unique())
            unique_campuses = sorted(df[required_cols['campus']].dropna().unique())
            unique_semesters = sorted(df[required_cols['semester']].dropna().unique())
            
            # Populate campus dropdown
            self.campus_combo['values'] = [str(c) for c in unique_campuses]
            if len(unique_campuses) == 1:
                self.campus_var.set(str(unique_campuses[0]))
            
            # Create semester checkboxes
            self._create_semester_checkboxes(unique_semesters)
            
            # Update progress
            self.progress_var.set(90)
            self.root.update_idletasks()
            
            # Update file info display
            self.update_file_info(unique_programs, unique_campuses, unique_semesters, len(df))
            
            # Update filter values dropdown 
            self.filter_value_combo['values'] = []
            
            # Add to recent files list (if not already there)
            if filename not in self.recent_files:
                self.recent_files.append(filename)
                # Keep only the last 10 files
                self.recent_files = self.recent_files[-10:]
                self.settings["recent_files"] = self.recent_files
                self.save_settings()
            
            # Complete progress
            self.progress_var.set(100)
            self.root.update_idletasks()
            time.sleep(0.3)  # Brief pause to show completion
            
            self.hide_progress()
            self._update_status(f"✅ {os.path.basename(filename)} loaded successfully - Ready for report generation.")
            print(f"✅ File loaded successfully! Ready to generate SSSIHL reports.")
            
        except Exception as e:
            self.hide_progress()
            import traceback
            traceback.print_exc()
            messagebox.showerror("Error", f"Error processing Excel file: {str(e)}")
            print(f"❌ Error loading file: {str(e)}")
            self._update_status("❌ Error loading Excel file.")
    
    def _create_semester_checkboxes(self, semesters):
        """Create checkboxes for semesters"""
        # Clear existing checkboxes
        for widget in self.checkbox_frame.winfo_children():
            widget.destroy()
        
        # Clear the variables dictionary
        self.semester_vars.clear()
        
        # Create checkbox layout - 2 columns
        for i, sem in enumerate(semesters):
            sem_str = str(sem)
            self.semester_vars[sem_str] = tk.BooleanVar(value=False)
            
            # Create modern checkbox
            cb = ttk.Checkbutton(
                self.checkbox_frame, 
                text=sem_str, 
                variable=self.semester_vars[sem_str],
                style='TCheckbutton'
            )
            
            # Grid layout with 2 columns
            cb.grid(row=i//2, column=i%2, sticky=tk.W, padx=(0, 15), pady=5)
    
    def update_file_info(self, programs, campuses, semesters, total_students):
        """Update the file information display"""
        self.file_info.configure(state="normal")
        self.file_info.delete(1.0, tk.END)
        
        programs_str = ", ".join([str(p) for p in programs[:3]])  # Show first 3
        if len(programs) > 3:
            programs_str += f" ... ({len(programs)} total)"
            
        campuses_str = ", ".join([str(c) for c in campuses])
        semesters_str = ", ".join([str(s) for s in semesters])
        
        self.file_info.insert(tk.END, f"📚 Programs: {programs_str}\n\n")
        self.file_info.insert(tk.END, f"🏛️ Campuses: {campuses_str}\n\n")
        self.file_info.insert(tk.END, f"📅 Semesters: {semesters_str}\n\n")
        self.file_info.insert(tk.END, f"👥 Total Students: {total_students}")
        
        self.file_info.configure(state="disabled")
    
    def show_progress(self):
        """Show the progress bar"""
        self.progress_var.set(0)
        self.progress.pack(side=tk.TOP, fill=tk.X, pady=(0, 10))
        self.root.update_idletasks()
    
    def hide_progress(self):
        """Hide the progress bar"""
        self.progress.pack_forget()
        self.root.update_idletasks()
    
    def on_filter_change(self, event):
        """Handle filter type change"""
        filter_type = self.filter_var.get()
        
        # Clear current values
        self.filter_value_combo['values'] = []
        self.filter_value_var.set("")
        
        # Set values based on filter type
        if hasattr(self, 'current_df') and self.current_df is not None:
            if filter_type == "Program" and 'program' in self.current_cols:
                values = sorted(self.current_df[self.current_cols['program']].dropna().unique())
                self.filter_value_combo['values'] = [str(v) for v in values]
            elif filter_type == "Campus" and 'campus' in self.current_cols:
                values = sorted(self.current_df[self.current_cols['campus']].dropna().unique())
                self.filter_value_combo['values'] = [str(v) for v in values]
            elif filter_type == "Semester" and 'semester' in self.current_cols:
                values = sorted(self.current_df[self.current_cols['semester']].dropna().unique())
                self.filter_value_combo['values'] = [str(v) for v in values]
    
    def apply_data_filter(self):
        """Apply filter to the data preview"""
        self.refresh_data_preview()
    
    def reset_data_filter(self):
        """Reset data filters"""
        self.filter_var.set("All")
        self.filter_value_var.set("")
        self.refresh_data_preview()
    
    def refresh_data_preview(self):
        """Refresh the data preview based on current filters"""
        if not hasattr(self, 'current_df') or self.current_df is None:
            return
        
        # Clear current treeview
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        # Get filtered dataframe
        df = self.current_df
        
        # Apply filter if selected
        filter_type = self.filter_var.get()
        filter_value = self.filter_value_var.get()
        
        if filter_type != "All" and filter_value:
            col_key = filter_type.lower()
            if col_key in self.current_cols:
                col_name = self.current_cols[col_key]
                df = df[df[col_name].astype(str) == filter_value]
        
        # Update stats
        total_rows = len(df)
        self.stats_label.config(text=f"📊 Showing {total_rows} records")
        
        # Configure treeview columns
        columns = list(df.columns)
        self.tree['columns'] = columns
        
        # Set column widths and headings
        for col in columns:
            self.tree.column(col, width=100)
            self.tree.heading(col, text=col)
        
        # Adjust index column width
        self.tree.column("#0", width=60)
        
        # Add data rows (limit to first 1000 rows for performance)
        max_rows = min(1000, len(df))
        for i in range(max_rows):
            row = df.iloc[i]
            values = [str(row[col]) for col in columns]
            self.tree.insert("", "end", text=str(i+1), values=values)
        
        # If more than 1000 rows, add a message
        if len(df) > 1000:
            self.tree.insert("", "end", text="...", values=["Showing first 1000 rows only"])
    
    def preview_data(self):
        """Switch to the data preview tab"""
        self.notebook.select(1)  # Switch to data preview tab
    
    def clear_console(self):
        """Clear the console output"""
        self.console.configure(state="normal")
        self.console.delete(1.0, tk.END)
        self.console.insert(tk.END, "🚀 SSSIHL Academic Report Generator Pro Console\n")
        self.console.insert(tk.END, "=" * 50 + "\n")
        self.console.insert(tk.END, "Console cleared. Ready for new operations.\n\n")
        self.console.configure(state="disabled")
    
    def save_console_log(self):
        """Save console log to a file"""
        if not self.redirect.buffer.getvalue():
            messagebox.showinfo("Info", "Console is empty. Nothing to save.")
            return
            
        filename = filedialog.asksaveasfilename(
            title="Save Console Log",
            filetypes=[("Text files", "*.txt"), ("Log files", "*.log"), ("All files", "*.*")],
            defaultextension=".txt"
        )
        
        if filename:
            try:
                with open(filename, 'w') as f:
                    f.write(self.redirect.buffer.getvalue())
                messagebox.showinfo("Success", f"Console log saved to {filename}")
            except Exception as e:
                messagebox.showerror("Error", f"Error saving log: {str(e)}")
    
    def generate_report(self):
        """Generate the academic report with SSSIHL formatting"""
        # Get input values
        excel_file = self.excel_path.get()
        year = self.year.get()
        month = self.month.get()
        campus = self.campus_var.get()
        report_type = self.report_type.get()
        
        # Get selected semesters
        selected_semesters = [sem for sem, var in self.semester_vars.items() if var.get()]
        
        if not selected_semesters:
            messagebox.showerror("Error", "Please select at least one semester")
            return
        
        semester = ", ".join(selected_semesters)
        
        # Validate inputs
        if not all([excel_file, year, semester, month, campus]):
            messagebox.showerror("Error", "All fields are required!")
            return
        
        if not os.path.exists(excel_file):
            messagebox.showerror("Error", f"Excel file does not exist: {excel_file}")
            return
        
        # Switch to console tab
        self.notebook.select(2)  # Switch to console tab
        
        # Clear console and show status
        self._update_status("🚀 Generating SSSIHL report...")
        self.console.configure(state="normal")
        self.console.delete(1.0, tk.END)
        self.console.insert(tk.END, "🚀 SSSIHL Academic Report Generator Pro Console\n")
        self.console.insert(tk.END, "=" * 50 + "\n")
        self.console.configure(state="disabled")
        
        # Show progress bar
        self.show_progress()
        self.progress_var.set(10)
        self.root.update_idletasks()
        
        try:
            # Load Excel file to get programs
            df = pd.read_excel(excel_file)
            df.columns = [str(col) for col in df.columns]
            
            # Progress update
            self.progress_var.set(30)
            self.root.update_idletasks()
            
            # Get list of programs
            programs = df['Program'].dropna().unique().tolist()
            
            # Filter for selected campus if needed
            if campus.upper() != "ALL CAMPUSES":
                df_campus = df[df['Campus'].str.upper() == campus.upper()]
                if df_campus.empty:
                    self.hide_progress()
                    messagebox.showerror("Error", f"No data found for campus: {campus}")
                    self._update_status(f"❌ Error: No data for campus {campus}.")
                    return
                programs = df_campus['Program'].dropna().unique().tolist()
            
            # Progress update
            self.progress_var.set(50)
            self.root.update_idletasks()
            
            # Generate save path
            save_path = self.create_document_path(excel_file, year, semester, month, campus, report_type)
            
            print(f"🎯 Starting {report_type} report generation...")
            print(f"📊 Report Configuration:")
            print(f"   📅 Year: {year}")
            print(f"   📆 Month: {month}")
            print(f"   🏛️ Campus: {campus}")
            print(f"   🎓 Semesters: {semester}")
            print(f"   📚 Programs: {len(programs)} programs found")
            print(f"   💾 Save Path: {save_path}")
            
            # Run the report generation in a separate thread
            def run_report():
                try:
                    self._update_status(f"📝 Generating {report_type} report with SSSIHL formatting...")
                    
                    # Progress update - mid-generation
                    self.root.after(0, lambda: self.progress_var.set(70))
                    
                    # Generate the report
                    if report_type == "NO_TAI":
                        result_path = generate_no_tai_programs_report(
                            excel_file, year, semester, month, campus, programs, save_path
                        )
                    else:
                        result_path = self.populate_doc_template(
                            excel_file, year, semester, month, campus, programs, save_path, report_type
                        )
                    
                    # Final progress update
                    self.root.after(0, lambda: self.progress_var.set(100))
                    self.root.after(300, self.hide_progress)  # Hide progress after a short delay
                    
                    # Open the generated document
                    print(f"📄 Opening generated document: {result_path}")
                    document_opened = open_word_document(result_path)
                    
                    # Show success message
                    success_msg = f"🎉 SSSIHL {report_type} Report Generated Successfully!\n\n"
                    success_msg += f"📁 Saved to: {result_path}\n\n"
                    success_msg += f"📋 Report includes proper SSSIHL formatting:\n"
                    success_msg += f"   • Official university header and letterhead\n"
                    success_msg += f"   • Professional table layout with borders\n"
                    success_msg += f"   • Page numbering and footer\n"
                    success_msg += f"   • Semester and program grouping\n\n"
                    
                    if document_opened:
                        success_msg += "✅ Document opened automatically."
                    else:
                        success_msg += "⚠️ Could not open document automatically.\nPlease open it manually from the saved location."
                    
                    self.root.after(0, lambda: messagebox.showinfo("🎉 Report Generated Successfully", success_msg))
                    self.root.after(0, lambda: self._update_status(
                        f"✅ SSSIHL {report_type} report generated and opened: {os.path.basename(result_path)}"
                    ))
                    
                    print(f"✅ Report generation completed successfully!")
                    print(f"📊 Document saved and opened: {os.path.basename(result_path)}")
                    
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    self.root.after(0, lambda: messagebox.showerror(
                        "❌ Report Generation Error", f"An error occurred while generating the report:\n\n{str(e)}\n\nPlease check the console for detailed error information."
                    ))
                    print(f"❌ Error generating report: {str(e)}")
                    self.root.after(0, lambda: self._update_status("❌ Error generating report."))
                    self.root.after(0, self.hide_progress)
            
            # Start report generation in a separate thread
            threading.Thread(target=run_report).start()
            
        except Exception as e:
            self.hide_progress()
            import traceback
            traceback.print_exc()
            messagebox.showerror("Error", f"Error processing Excel file: {str(e)}")
            print(f"❌ Error processing Excel file: {str(e)}")
            self._update_status("❌ Error processing Excel file.")
    
    def _update_status(self, message):
        """Update the status bar message"""
        self.status_var.set(message)
        self.root.update_idletasks()

# Main entry point
if __name__ == "__main__":
    root = tk.Tk()
    app = ModernAcademicReportGenerator(root)
    root.mainloop()