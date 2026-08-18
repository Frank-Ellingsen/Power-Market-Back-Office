import os

def apply_partitions():
    print("Applying partition definitions to TMDL files...")
    base_dir = "BackOfficeAnalytics.SemanticModel/definition/tables"
    db_path = "C:\\\\Users\\\\frank\\\\Desktop\\\\Power Market BO\\\\sqlite\\\\backoffice.db"
    
    # 1. DimDate M Query
    date_query = f"""\tpartition Partition = m
\t\tmode: import
\t\tsource =
\t\t\tlet
\t\t\t    StartDate = #datetime(2026, 8, 1, 0, 0, 0),
\t\t\t    TotalHours = 30 * 24,
\t\t\t    ListHours = List.DateTimes(StartDate, TotalHours, #duration(0, 1, 0, 0)),
\t\t\t    Table = Table.FromList(ListHours, Splitter.SplitByNothing(), {{"datetime"}}, null, ExtraValues.Error),
\t\t\t    #"Changed Type" = Table.TransformColumnTypes(Table,{{{{\"datetime\", type datetime}}}}),
\t\t\t    #"Added Date" = Table.AddColumn(#"Changed Type", "date", each DateTime.Date([datetime]), type date),
\t\t\t    #"Added Year" = Table.AddColumn(#"Added Date", "year", each Date.Year([date]), Int64.Type),
\t\t\t    #"Added Month" = Table.AddColumn(#"Added Year", "month", each Date.Month([date]), Int64.Type),
\t\t\t    #"Added Day" = Table.AddColumn(#"Added Month", "day", each Date.Day([date]), Int64.Type),
\t\t\t    #"Added Hour" = Table.AddColumn(#"Added Day", "hour", each Time.Hour([datetime]), Int64.Type),
\t\t\t    #"Added Weekday" = Table.AddColumn(#"Added Hour", "weekday", each Date.DayOfWeekName([date]), type text),
\t\t\t    #"Added IsWeekend" = Table.AddColumn(#"Added Weekday", "is_weekend", each Date.DayOfWeek([date]) >= 5, type logical)
\t\t\tin
\t\t\t    #"Added IsWeekend"
"""

    tables = {
        "DimKraftverk.tmdl": "DimKraftverk",
        "DimFeiltype.tmdl": "DimFeiltype",
        "FactProduction.tmdl": "FactProduction",
        "FactImbalance.tmdl": "FactImbalance",
        "FactAnomaly.tmdl": "FactAnomaly"
    }
    
    # Apply standard SQLite tables
    for filename, tablename in tables.items():
        file_path = os.path.join(base_dir, filename)
        if not os.path.exists(file_path):
            print(f"Warning: File {file_path} not found.")
            continue
            
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
            
        # Check if partition already exists to avoid duplication
        if "\tpartition" in content:
            print(f"Partition already exists in {filename}, skipping...")
            continue
            
        partition_text = f"""
\tpartition Partition = m
\t\tmode: import
\t\tsource =
\t\t\tlet
\t\t\t    Source = Sqlite.Database(File.Contents("{db_path}")),
\t\t\t    Table = Source{{[Name="{tablename}"]}}[Data]
\t\t\tin
\t\t\t    Table
"""
        new_content = content.rstrip() + "\n" + partition_text
        with open(file_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(new_content)
        print(f"Added SQLite partition to {filename}.")
        
    # Apply DimDate partition
    date_file = os.path.join(base_dir, "DimDate.tmdl")
    if os.path.exists(date_file):
        with open(date_file, "r", encoding="utf-8") as f:
            content = f.read()
            
        if "\tpartition" not in content:
            new_content = content.rstrip() + "\n\n" + date_query
            with open(date_file, "w", encoding="utf-8", newline="\n") as f:
                f.write(new_content)
            print("Added custom Date/Time query partition to DimDate.tmdl.")
        else:
            print("Partition already exists in DimDate.tmdl, skipping...")
            
    print("Partition injection complete.")

if __name__ == "__main__":
    apply_partitions()
