def main():

    import maya.cmds as cmds

    unc_dict = {"M:/": "//supafiles.isi01.supamonks.lan/WORKING/"}
    references = cmds.file(q=True, r=True)

    if not references:
        print("No references found, skipping convert reference to unc.")

    for reference_path in references:
        if not reference_path:
            continue
        new_path = reference_path
        for drive_letter, unc_path in unc_dict.items():
            if reference_path.startswith(drive_letter):
                print("replacing")
                new_path = new_path.replace(drive_letter, unc_path)
        if new_path == reference_path:
            continue

        # Get the reference node
        reference_node = cmds.referenceQuery(reference_path, rfn=True)

        try:
            cmds.file(new_path, loadReference=reference_node)
            print(f"Updated: {reference_path} -> {new_path}")
        except Exception as e:
            print(f"Failed to update reference:\n  {reference_path}\n  Error: {e}")


if __name__ == "__main__":
    main()

