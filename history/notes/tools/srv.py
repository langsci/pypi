import sys, os, paramiko
HOST='langsci.press'
def client():
    c=paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST,username='root',key_filename=os.environ.get('SRV_KEY_FILE'),timeout=30,allow_agent=False,look_for_keys=False)
    return c
def run(c,cmd,timeout=900):
    stdin,stdout,stderr=c.exec_command(cmd,timeout=timeout,get_pty=False)
    out=stdout.read().decode('utf-8','replace'); err=stderr.read().decode('utf-8','replace'); rc=stdout.channel.recv_exit_status()
    return rc,out,err
if __name__=='__main__':
    c=client()
    if sys.argv[1]=='put':
        sftp=c.open_sftp(); sftp.put(sys.argv[2],sys.argv[3]); sftp.close(); print('uploaded')
    else:
        rc,out,err=run(c,sys.argv[1]); print(out,end=''); 
        if err: print('STDERR:',err,end='')
        print('rc',rc)
