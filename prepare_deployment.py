import os
import zipfile

def create_deployment_zip():
    zip_name = "CommSafe_Global.zip"
    exclude_list = [
        'CommSafe_Global.zip', 
        'prepare_deployment.py', 
        '__pycache__', 
        '.git', 
        '.vscode', 
        'instance', 
        'safety.db', 
        'venv',
        '.env' # Exclude .env for security; you'll set these on the server dashboard
    ]
    exclude_ext = ['.pyc', '.db', '.log']

    print(f"Creating {zip_name}...")
    
    with zipfile.ZipFile(zip_name, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk('.'):
            # Filter directories
            dirs[:] = [d for d in dirs if d not in exclude_list]
            
            for file in files:
                file_path = os.path.join(root, file)
                rel_path = os.path.relpath(file_path, '.')
                
                # Check if file should be excluded
                if any(ex in rel_path for ex in exclude_list):
                    continue
                if any(file.endswith(ext) for ext in exclude_ext):
                    continue
                
                print(f" Adding: {rel_path}")
                zipf.write(file_path, rel_path)

    print("\n" + "="*40)
    print(f" SUCCESS: {zip_name} created!")
    print("="*40)
    print("Next Steps:")
    print("1. Go to PythonAnywhere.com or Render.com")
    print("2. Upload this ZIP file.")
    print("3. Your app will be live on the Global Cell Tower network!")
    print("="*40)

if __name__ == "__main__":
    create_deployment_zip()
